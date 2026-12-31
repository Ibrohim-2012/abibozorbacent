"""API'ning umumiy qismi: xato kodlari, urinishlar chegarasi."""

from django.core.cache import cache
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle
from rest_framework.views import exception_handler


def first_code(value):
    while isinstance(value, (list, dict)):
        value = next(iter(value.values() if isinstance(value, dict) else value), "invalid")
    return value


def error_codes(exc, context):
    """Xatolar kod bilan qaytadi: {"errors": {"phone": "taken"}}. Matnini (uz/ru) sayt tanlaydi."""
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, ValidationError):
        codes = exc.get_codes()
        if not isinstance(codes, dict):
            codes = {"form": codes}
        errors = {("form" if k == "non_field_errors" else k): first_code(v) for k, v in codes.items()}
    else:
        # Throttled(code=...) o'z kodini beradi
        errors = {"form": response.data["detail"].code}
    response.data = {"errors": errors}
    return response


class IpThrottle(ScopedRateThrottle):
    """Doim IP bo'yicha. DRF'niki kirgan odamni hisob bo'yicha sanaydi: ko'p hisob ochib aylanib o'tsa bo'lardi."""

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class Attempts:
    """
    Noto'g'ri parollarni sanaydi. Raqamlar e'lonlarda ochiq turadi, shuning uchun bitta IP
    raqam egasini bloklab qo'ya olmaydi: qattiq chegara raqam + IP bo'yicha, kengi raqam bo'yicha.
    """

    WINDOW = 15 * 60

    def __init__(self, request, who):
        ip = BaseThrottle().get_ident(request)
        self.limits = {f"attempts:{who}:{ip}": 10, f"attempts:{who}": 100}

    def check(self):
        if any(cache.get(key, 0) >= limit for key, limit in self.limits.items()):
            raise Throttled(wait=self.WINDOW)

    def fail(self):
        for key in self.limits:
            cache.add(key, 0, self.WINDOW)
            try:
                cache.incr(key)
            except ValueError:  # muddati aynan shu paytda tugagan
                cache.set(key, 1, self.WINDOW)

    def reset(self):
        cache.delete_many(self.limits)
