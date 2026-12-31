from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.db import IntegrityError, transaction
from django.middleware.csrf import get_token
from rest_framework.exceptions import NotAuthenticated, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from urllib.parse import urlencode

from django.shortcuts import redirect

from . import codes, google
from .api import Attempts, IpThrottle
from .authentication import SessionAuth
from .models import User, by_login
from .serializers import (
    CodeSerializer,
    LoginSerializer,
    PasswordSerializer,
    RegisterSerializer,
    ResetSerializer,
    UserSerializer,
)


def validated(serializer):
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class GuestView(APIView):
    """Kirmagan foydalanuvchi uchun. DRF bunda CSRF'ni o'zi tekshirmaydi, shuning uchun qo'lda."""

    permission_classes = [AllowAny]
    throttle_classes = [IpThrottle]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        SessionAuth().enforce_csrf(request)


def taken():
    return ValidationError({"login": "Ro'yxatdan o'tgan"}, "taken")


class CodeView(GuestView):
    """Parolni tiklash kodi. Hisob yo'q bo'lsa ham javob bir xil: kim ro'yxatda borligi bilinmaydi."""

    throttle_scope = "code"

    def post(self, request):
        data = validated(CodeSerializer(data=request.data))
        login_, purpose = data["login"], data["purpose"]
        exists = User.objects.filter(**by_login(login_)).exists()
        if purpose == "register" and exists:
            raise taken()
        codes.limit(login_)
        if purpose == "register" or exists:
            codes.send(login_, purpose)
        return Response(status=204)


class RegisterView(GuestView):
    """Birinchi so'rov (kodsiz) maydonlarni tekshirib kod yuboradi, ikkinchisi (kod bilan) hisob ochadi."""

    throttle_scope = "register"

    def post(self, request):
        data = validated(RegisterSerializer(data=request.data))
        login_, code = data.pop("login"), data.pop("code", None)
        data.pop("accept_terms")
        if User.objects.filter(**by_login(login_)).exists():
            raise taken()
        if code is None:
            codes.limit(login_)
            codes.send(login_, "register")
            return Response(status=204)
        codes.check(login_, "register", code)
        contact = by_login(login_)
        contact[f"{next(iter(contact))}_verified"] = True
        try:
            with transaction.atomic():
                user = User.objects.create_user(**data, **contact)
        except IntegrityError as e:
            raise taken() from e
        codes.use(login_, "register")
        login(request, user)
        return Response({"user": UserSerializer(user).data}, 201)


class ResetView(GuestView):
    throttle_scope = "login"

    def post(self, request):
        data = validated(ResetSerializer(data=request.data))
        login_ = data["login"]
        codes.check(login_, "reset", data["code"])
        user = User.objects.filter(**by_login(login_), is_active=True).first()
        if user is None:
            raise ValidationError({"code": "Kod eskirgan"}, "code_expired")
        user.set_password(data["password"])
        setattr(user, "email_verified" if "@" in login_ else "phone_verified", True)
        user.save()
        codes.use(login_, "reset")
        Attempts(request, login_).reset()
        login(request, user)
        return Response({"user": UserSerializer(user).data})


class LoginView(GuestView):
    throttle_scope = "login"

    def post(self, request):
        data = validated(LoginSerializer(data=request.data))
        attempts = Attempts(request, data["login"])
        attempts.check()
        user = authenticate(request, username=data["login"], password=data["password"])
        if user is None:
            attempts.fail()
            raise ValidationError({"form": "Login yoki parol noto'g'ri"}, "wrong_credentials")
        attempts.reset()
        login(request, user)
        return Response({"user": UserSerializer(user).data})


class LogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response(status=204)


class PasswordView(APIView):
    def post(self, request):
        data = validated(PasswordSerializer(data=request.data))
        user = request.user
        attempts = Attempts(request, user.phone or user.email)
        attempts.check()
        if not user.check_password(data["current"]):
            attempts.fail()
            raise ValidationError({"current": "Hozirgi parol noto'g'ri"}, "wrong_password")
        attempts.reset()
        user.set_password(data["new"])
        user.save(update_fields=["password"])
        # Bu qurilma kirgan holda qoladi, boshqalari chiqib ketadi
        update_session_auth_hash(request, user)
        return Response(status=204)


class MeView(APIView):
    permission_classes = [AllowAny]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method in ("PATCH", "DELETE") and not request.user.is_authenticated:
            raise NotAuthenticated

    def get(self, request):
        """Sayt ochilganda chaqiriladi: kim kirganini aytadi va csrftoken cookie'sini beradi."""
        get_token(request)
        user = UserSerializer(request.user).data if request.user.is_authenticated else None
        return Response({"user": user})

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        validated(serializer)
        serializer.save()
        return Response({"user": serializer.data})

    def delete(self, request):
        user = request.user
        logout(request)
        user.delete()
        return Response(status=204)


class ProvidersView(APIView):
    """Saytda qaysi kirish usullari yoqilgan. Tugmalar shu bo'yicha ko'rinadi."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"google": google.enabled()})


class GoogleStartView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if not google.enabled():
            raise ValidationError({"form": "Google sozlanmagan"}, "not_configured")
        state = google.new_state()
        request.session["google_state"] = state
        request.session["google_next"] = next_path(request.query_params.get("next"))
        return redirect(google.start_url(state))


class GoogleCallbackView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        expected = request.session.pop("google_state", None)
        next_ = request.session.pop("google_next", "/kabinet")
        if not google.enabled() or not expected or request.query_params.get("state") != expected:
            return self.fail("bad_state")
        if request.query_params.get("error") or not request.query_params.get("code"):
            return self.fail("cancelled")
        try:
            profile = google.fetch_profile(request.query_params["code"])
        except google.GoogleError:
            return self.fail("google_failed")
        user = User.objects.filter(email=profile["email"]).first()
        # Tasdiqlanmagan emailli hisobga Google orqali ulanmaymiz: aks holda kimdir oldindan
        # o'sha emailni egallab, keyin Google bilan kirib olishi mumkin. Egasi parolni tiklash kodi bilan tasdiqlaydi
        if user is not None and not user.email_verified:
            return self.fail("unverified_email")
        if user is None:
            user = User(email=profile["email"], name=(profile["name"] or profile["email"].split("@")[0])[:40])
            user.email_verified = True
            user.set_unusable_password()
            user.save()
        if not user.is_active:
            return self.fail("blocked")
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return redirect(next_)

    def fail(self, code):
        return redirect("/kirish?" + urlencode({"xato": code}))


def next_path(value):
    """Faqat sayt ichidagi yo'l: tashqi saytga yo'naltirmaydi"""
    return value if value and value.startswith("/") and not value.startswith(("//", "/\\")) else "/kabinet"
