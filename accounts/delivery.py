"""Tasdiqlash kodini SMS yoki email bilan yuborish."""

import json
import logging
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.mail import send_mail

log = logging.getLogger(__name__)
ESKIZ = "https://notify.eskiz.uz/api"


class DeliveryError(Exception):
    pass


def eskiz(path, data, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with urlopen(Request(ESKIZ + path, urlencode(data).encode(), headers), timeout=10) as response:
        return json.load(response)


def send(to, code):
    text = f"ABIBOZOR tasdiqlash kodi: {code}. Uni hech kimga aytmang."
    is_email = "@" in to
    configured = settings.EMAIL_HOST if is_email else settings.ESKIZ_EMAIL
    if not configured:
        if not settings.DEBUG:
            raise DeliveryError("yuborish sozlanmagan")
        # Lokal sinov: kod Django terminaliga chiqadi
        print(f"\n*** {to} uchun kod: {code} ***\n", flush=True)
        return
    try:
        if is_email:
            send_mail("ABIBOZOR tasdiqlash kodi", text, None, [to])
        else:
            token = eskiz("/auth/login", {"email": settings.ESKIZ_EMAIL, "password": settings.ESKIZ_PASSWORD})["data"]["token"]
            eskiz("/message/sms/send", {"mobile_phone": to.lstrip("+"), "message": text, "from": settings.ESKIZ_FROM}, token)
    except Exception as error:
        log.exception("Kod yuborilmadi")
        raise DeliveryError("yuborilmadi") from error
