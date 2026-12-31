"""Google bilan kirish (OAuth 2.0, authorization code). Kalitlar bo'lmasa, hech narsa qilmaydi."""

import json
import secrets
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


class GoogleError(Exception):
    pass


def enabled():
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def start_url(state):
    return AUTH_URL + "?" + urlencode({
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    })


def _post_json(url, data=None, headers=None):
    body = urlencode(data).encode() if data else None
    with urlopen(Request(url, body, headers or {}), timeout=10) as response:
        return json.load(response)


def fetch_profile(code):
    """Kodni tokenga almashtiradi, keyin foydalanuvchi ma'lumotini oladi. Email tasdiqlangan bo'lishi shart."""
    try:
        token = _post_json(TOKEN_URL, {
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "grant_type": "authorization_code",
        })["access_token"]
        info = _post_json(USERINFO_URL, headers={"Authorization": f"Bearer {token}"})
    except (OSError, KeyError, ValueError) as error:
        raise GoogleError("google javob bermadi") from error
    if not info.get("email_verified") or not info.get("email"):
        raise GoogleError("email tasdiqlanmagan")
    return {"email": info["email"].strip().lower(), "name": (info.get("name") or "").strip()}


def new_state():
    return secrets.token_urlsafe(24)
