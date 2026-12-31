from django.conf import settings
from django.db.models import BigIntegerField, Case, F, When

from .models import Ad, normalize

# USD narxni so'mga o'girib solishtirish
IN_UZS = Case(
    When(currency=Ad.Currency.USD, then=F("price") * settings.USD_RATE),
    default=F("price"),
    output_field=BigIntegerField(),
)
SORTS = {"cheap": ["uzs", "-id"], "expensive": ["-uzs", "-id"]}


def number(value, digits=12):
    """Noto'g'ri yoki bazaga sig'maydigan son o'rniga None"""
    value = value or ""
    return int(value) if value.isascii() and value.isdigit() and len(value) <= digits else None


def search(params):
    """Parametrlar saytdagi URL bilan bir xil: q, cat, region, min, max, cur, condition, tag, seller, sort."""
    ads = Ad.objects.filter(is_active=True).annotate(uzs=IN_UZS)
    for word in normalize(params.get("q", ""))[:200].split()[:10]:
        ads = ads.filter(search_text__contains=word)
    for param, field in (("cat", "category__slug"), ("region", "region"), ("condition", "condition")):
        if value := params.get(param, "").replace("\0", ""):
            ads = ads.filter(**{field: value})
    if params.get("tag") == "vip":
        ads = ads.filter(is_vip=True)
    if seller := params.get("seller"):
        # namuna sotuvchilar ("s1") serverda yo'q
        ads = ads.filter(owner_id=number(seller, 18) or 0)
    rate = settings.USD_RATE if params.get("cur") == "USD" else 1
    if low := number(params.get("min")):
        ads = ads.filter(uzs__gte=low * rate)
    if high := number(params.get("max")):
        ads = ads.filter(uzs__lte=high * rate)
    return ads.order_by(*SORTS.get(params.get("sort"), ["-created_at", "-id"]))
