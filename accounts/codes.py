"""Bir martalik 6 xonali kod. Bazada emas, keshda va faqat xeshi turadi."""

import secrets

from django.core.cache import cache
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework.exceptions import Throttled, ValidationError

from . import delivery

TTL = 10 * 60
RESEND = 60
PER_HOUR = 5
TRIES = 5


def digest(login, code):
    return salted_hmac("kod", f"{login}:{code}", algorithm="sha256").hexdigest()


def limit(login):
    """Bitta raqam yoki emailga SMS yog'dirib bo'lmasin."""
    if not cache.add(f"code-wait:{login}", 1, RESEND):
        raise Throttled(wait=RESEND, code="code_wait")
    cache.add(f"code-count:{login}", 0, 60 * 60)
    if cache.incr(f"code-count:{login}") > PER_HOUR:
        raise Throttled(wait=60 * 60)


def send(login, purpose):
    code = f"{secrets.randbelow(10**6):06}"
    try:
        delivery.send(login, code)
    except delivery.DeliveryError as error:
        cache.delete(f"code-wait:{login}")
        raise ValidationError({"form": "Kod yuborilmadi"}, "send_failed") from error
    cache.set(f"code:{purpose}:{login}", digest(login, code), TTL)


def check(login, purpose, code):
    """Noto'g'ri bo'lsa xato beradi. To'g'ri kod use() chaqirilguncha saqlanadi."""
    key = f"code:{purpose}:{login}"
    expected = cache.get(key)
    # Avval urinish o'rni band qilinadi, keyin solishtiriladi: add() atomar,
    # shuning uchun parallel so'rovlar ham TRIES tadan ortiq taxmin qila olmaydi
    slot = next((i for i in range(TRIES) if cache.add(f"code-try:{expected}:{i}", 1, TTL)), None) if expected else None
    if slot is not None and constant_time_compare(expected, digest(login, code)):
        return
    if slot is None or slot == TRIES - 1:
        cache.delete(key)
        raise ValidationError({"code": "Kod eskirgan"}, "code_expired")
    raise ValidationError({"code": "Kod noto'g'ri"}, "wrong_code")


def use(login, purpose):
    cache.delete(f"code:{purpose}:{login}")
