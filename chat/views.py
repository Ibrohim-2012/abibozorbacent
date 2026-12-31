from django.db import transaction
from django.db.models import Case, Count, F, Max, Q, When
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from ads.models import Ad
from ads.search import number

from .models import Chat, Message
from .serializers import NewMessageSerializer, chat_data, message_data


def my_chats(user):
    return (
        Chat.objects.filter(Q(buyer=user) | Q(seller=user))
        .select_related("ad", "buyer", "seller")
        .prefetch_related("ad__images")
    )


def refuse(code, message):
    raise ValidationError({"form": message}, code)


class PostThrottle(ScopedRateThrottle):
    """Faqat yozuvchi so'rovlar sanaladi, davriy o'qish emas. Hisob bo'yicha."""

    def allow_request(self, request, view):
        return request.method != "POST" or super().allow_request(request, view)


class ChatsView(APIView):
    throttle_classes = [PostThrottle]
    throttle_scope = "chat"

    def get(self, request):
        user = request.user
        chats = list(
            my_chats(user)
            .annotate(read=Case(When(buyer=user, then=F("buyer_read")), default=F("seller_read")))
            .annotate(
                last_id=Max("messages__id"),
                last_at=Max("messages__created_at"),
                unread=Count("messages", filter=Q(messages__id__gt=F("read")) & ~Q(messages__sender=user)),
            )
            # sotuvchi hali yozilmagan suhbatni ko'rmaydi
            .filter(Q(buyer=user) | Q(last_id__isnull=False))
            .order_by(Coalesce("last_at", "created_at").desc(), "-id")[:200]
        )
        last = Message.objects.in_bulk([c.last_id for c in chats if c.last_id])
        return Response({"results": [chat_data(c, user, last.get(c.last_id), c.unread) for c in chats]})

    def post(self, request):
        """E'lon bo'yicha suhbatni ochadi, bor bo'lsa o'shani qaytaradi."""
        pk = number(str(request.data.get("ad", "")), 18)
        ad = get_object_or_404(Ad, pk=pk)
        if ad.owner_id == request.user.id:
            refuse("own_ad", "O'z e'loningizga yozib bo'lmaydi")
        chat = Chat.objects.filter(ad=ad, buyer=request.user).first()
        created = False
        if chat is None:
            if not ad.is_active:
                refuse("inactive", "E'lon nofaol")
            chat, created = Chat.objects.get_or_create(ad=ad, buyer=request.user, defaults={"seller_id": ad.owner_id})
        return Response({"id": chat.id}, 201 if created else 200)


class MessagesView(APIView):
    throttle_classes = [PostThrottle]
    throttle_scope = "message"

    def get(self, request, pk):
        """Oxirgi xabarlar, eskisidan yangisiga."""
        chat = get_object_or_404(my_chats(request.user), pk=pk)
        limit = min(number(request.query_params.get("limit"), 4) or 50, 1000)
        rows = list(chat.messages.order_by("-id")[: limit + 1])
        return Response({
            "more": len(rows) > limit,
            "results": [message_data(m, request.user) for m in reversed(rows[:limit])],
        })

    def post(self, request, pk):
        user = request.user
        chat = get_object_or_404(my_chats(user), pk=pk)
        serializer = NewMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if "price" in data:
            if chat.buyer_id != user.id:
                refuse("offer_not_allowed", "Narxni faqat xaridor taklif qiladi")
            if not chat.ad or not chat.ad.is_active:
                refuse("inactive", "E'lon nofaol")
            data["currency"] = chat.ad.currency
        with transaction.atomic():
            # Bir suhbatga yozishlar navbat bilan: kichik id'li xabar keyinroq paydo bo'lib, o'qilgan deb qolmasin
            Chat.objects.select_for_update().get(pk=chat.pk)
            message = Message.objects.create(chat=chat, sender=user, **data)
        return Response(message_data(message, user), 201)


class ReadView(APIView):
    def post(self, request, pk):
        """last: ekranda ko'ringan oxirgi xabar. Belgi faqat oldinga suriladi."""
        chat = get_object_or_404(my_chats(request.user), pk=pk)
        last = number(str(request.data.get("last", "")), 18) or 0
        seen = chat.messages.filter(id__lte=last).aggregate(n=Max("id"))["n"]
        if seen:
            field = chat.read_field(request.user)
            Chat.objects.filter(pk=chat.pk, **{f"{field}__lt": seen}).update(**{field: seen})
        return Response(status=204)
