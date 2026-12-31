import hashlib

from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_datetime
from django.utils.timezone import is_aware
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.api import IpThrottle

from .images import read_order, save_images
from .models import Ad, Category, Report
from .search import number, search
from .serializers import AdSerializer, ReportSerializer

FULL = Ad.objects.select_related("category", "owner").prefetch_related("images")


def answer(request, ads, many=False):
    return AdSerializer(ads, many=many, context={"request": request}).data


def save_ad(request, ad=None):
    serializer = AdSerializer(ad, data=request.data, partial=ad is not None, context={"request": request})
    serializer.is_valid(raise_exception=True)
    order = request.data.get("order")
    images = None if order is None else read_order(ad, str(order), request.FILES.getlist("images"))
    with transaction.atomic():
        # is_active: formada yuborilmagan belgini DRF "yo'q" deb oladi, yangi e'lon esa doim faol
        saved = serializer.save() if ad else serializer.save(owner=request.user, is_active=True)
        if images is not None:
            save_images(saved, images)
    return answer(request, FULL.get(pk=saved.pk))


class AdsView(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    parser_classes = [JSONParser, MultiPartParser]
    throttle_scope = "publish"

    def get_throttles(self):
        return [ScopedRateThrottle()] if self.request.method == "POST" else []

    def get(self, request):
        params = request.query_params
        if "ids" in params:
            # sevimlilar va solishtirish: nofaol e'lon ham ko'rinadi, sahifasida shunday deb yoziladi
            ids = [n for i in params["ids"].split(",")[:200] if (n := number(i, 18))]
            return Response({"results": answer(request, FULL.filter(id__in=ids), many=True)})
        ads = search(params)
        count = ads.count()
        size = min(number(params.get("limit"), 3) or 24, 48)
        start = ((number(params.get("page"), 6) or 1) - 1) * size
        rows = ads.select_related("category", "owner").prefetch_related("images")[start : start + size]
        data = {"count": count, "more": count > start + size, "results": answer(request, rows, many=True)}
        try:
            since = parse_datetime(params.get("since", ""))
        except ValueError:
            since = None
        if since and is_aware(since):
            data["fresh"] = ads.filter(created_at__gt=since).count()
        return Response(data)

    def post(self, request):
        return Response(save_ad(request), 201)


class MineView(APIView):
    def get(self, request):
        return Response({"results": answer(request, FULL.filter(owner=request.user), many=True)})


class CountsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        rows = Category.objects.annotate(n=Count("ads", filter=Q(ads__is_active=True)))
        return Response(dict(rows.values_list("slug", "n")))


class AdView(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    parser_classes = [JSONParser, MultiPartParser]

    def get(self, request, pk):
        return Response(answer(request, get_object_or_404(FULL, pk=pk)))

    def patch(self, request, pk):
        return Response(save_ad(request, get_object_or_404(FULL, pk=pk, owner=request.user)))

    def delete(self, request, pk):
        get_object_or_404(Ad, pk=pk, owner=request.user).delete()
        return Response(status=204)


class PhoneView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [IpThrottle]
    throttle_scope = "phone"

    def get(self, request, pk):
        return Response({"phone": get_object_or_404(Ad, pk=pk, is_active=True).phone})


class ViewView(APIView):
    """Bir odam bir kunda bir marta sanaladi, egasi sanalmaydi."""

    permission_classes = [AllowAny]

    def post(self, request, pk):
        ad = get_object_or_404(Ad, pk=pk, is_active=True)
        if ad.owner_id != request.user.id:
            who = request.user.pk or f"{IpThrottle().get_ident(request)} {request.headers.get('User-Agent', '')}"
            key = "view:" + hashlib.sha256(f"{pk} {who}".encode()).hexdigest()
            if cache.add(key, 1, 24 * 60 * 60):
                Ad.objects.filter(pk=pk).update(views=F("views") + 1)
        return Response(status=204)


class ReportView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [IpThrottle]
    throttle_scope = "report"

    def post(self, request, pk):
        ad = get_object_or_404(Ad, pk=pk)
        serializer = ReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user if request.user.is_authenticated else None
        if user:
            Report.objects.filter(ad=ad, user=user, resolved=False).delete()
        serializer.save(ad=ad, user=user)
        return Response(status=204)
