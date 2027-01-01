import re

from django.conf import settings
from django.core.validators import MinLengthValidator, MinValueValidator
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from accounts.models import Region, phone_validator


# Kirill harflarini lotinga: "квартира" va "kvartira" bir xil qidiriladi
CYRILLIC = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z",
    "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh",
    "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya", "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h",
}


def normalize(text):
    """Qidiruv uchun: kichik harf, bitta xil apostrof (oʻ, o’, o` hammasi o'), kirill → lotin."""
    text = re.sub("[ʻʼ’‘`]", "'", text.replace("\0", "")).lower()
    text = "".join(CYRILLIC.get(ch, ch) for ch in text)
    # Shahar nomi: "Toshkent" va "Ташкент" bir xil topiladi
    return text.replace("tashkent", "toshkent")


class Category(models.Model):
    slug = models.SlugField(unique=True)
    name_uz = models.CharField("nomi (uz)", max_length=40)
    name_ru = models.CharField("nomi (ru)", max_length=40)
    # Ish, xizmat, hayvon kabi bo'limlarda "yangi / ishlatilgan" ma'nosiz
    has_condition = models.BooleanField("holati so'raladi", default=True)
    order = models.PositiveSmallIntegerField("tartib", default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "kategoriya"
        verbose_name_plural = "kategoriyalar"

    def __str__(self):
        return self.name_uz


class Ad(models.Model):
    class Currency(models.TextChoices):
        UZS = "UZS", "so'm"
        USD = "USD", "dollar"

    class Condition(models.TextChoices):
        NEW = "Yangi"
        USED = "Ishlatilgan"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="ads", verbose_name="egasi")
    category = models.ForeignKey(Category, models.PROTECT, related_name="ads", verbose_name="kategoriya")
    title = models.CharField("sarlavha", max_length=70, validators=[MinLengthValidator(5)])
    description = models.TextField("tavsif", max_length=3000, validators=[MinLengthValidator(20)])
    price = models.PositiveBigIntegerField("narx", validators=[MinValueValidator(1)])
    currency = models.CharField("valyuta", max_length=3, choices=Currency, default=Currency.UZS)
    negotiable = models.BooleanField("kelishsa bo'ladi", default=False)
    condition = models.CharField("holati", max_length=12, choices=Condition, blank=True)
    region = models.CharField("viloyat", max_length=20, choices=Region)
    district = models.CharField("tuman", max_length=60, blank=True)
    phone = models.CharField("aloqa raqami", max_length=13, validators=[phone_validator])
    is_active = models.BooleanField("faol", default=True)
    is_vip = models.BooleanField("VIP", default=False)
    is_top = models.BooleanField("Top", default=False)
    # SQLite kirill harflarida katta-kichikni farqlaydi, shuning uchun tayyor matn saqlanadi
    search_text = models.TextField(editable=False, default="")
    views = models.PositiveIntegerField("ko'rishlar", default=0, editable=False)
    created_at = models.DateTimeField("joylangan", auto_now_add=True)
    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "e'lon"
        verbose_name_plural = "e'lonlar"
        constraints = [models.CheckConstraint(condition=models.Q(price__gte=1), name="ad_price_positive")]
        indexes = [
            models.Index(fields=["is_active", "-created_at"], name="ad_new"),
            models.Index(fields=["category", "is_active", "-created_at"], name="ad_category_new"),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        c = self.category
        self.search_text = normalize(f"{self.title} {self.description} {c.name_uz} {c.name_ru}")
        super().save(*args, **kwargs)


class AdImage(models.Model):
    ad = models.ForeignKey(Ad, models.CASCADE, related_name="images", verbose_name="e'lon")
    file = models.ImageField("rasm", upload_to="ads/%Y/%m/")
    # Eng kichigi asosiy rasm
    position = models.PositiveSmallIntegerField("tartib", default=0)

    class Meta:
        ordering = ["position", "id"]
        verbose_name = "rasm"
        verbose_name_plural = "rasmlar"


@receiver(post_delete, sender=AdImage)
def delete_file(instance, **kwargs):
    """Django yozuvni o'chiradi, faylni emas. E'lon yoki hisob o'chganda ham shu ishlaydi."""
    transaction.on_commit(lambda: instance.file.delete(save=False))


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="favorites")
    ad = models.ForeignKey(Ad, models.CASCADE, related_name="favorites")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "ad"], name="favorite_once")]


class SavedSearch(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="saved_searches")
    query = models.CharField(max_length=500)
    label = models.CharField(max_length=200)
    # Shundan keyin qo'shilgan e'lonlar "yangi" deb ko'rsatiladi
    seen_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        constraints = [models.UniqueConstraint(fields=["user", "query"], name="saved_search_once")]


class Report(models.Model):
    class Reason(models.TextChoices):
        FRAUD = "firib", "Firibgarlikka o'xshaydi"
        BANNED = "taqiq", "Taqiqlangan mahsulot"
        WRONG = "notogri", "Narx yoki ma'lumot noto'g'ri"
        SOLD = "sotilgan", "Allaqachon sotilgan"
        OTHER = "boshqa", "Boshqa sabab"

    ad = models.ForeignKey(Ad, models.CASCADE, related_name="reports", verbose_name="e'lon")
    # Kirmagan odam ham shikoyat qila oladi
    user = models.ForeignKey(settings.AUTH_USER_MODEL, models.SET_NULL, null=True, blank=True, verbose_name="kimdan")
    reason = models.CharField("sabab", max_length=10, choices=Reason)
    comment = models.TextField("izoh", max_length=1000, blank=True)
    created_at = models.DateTimeField("sana", auto_now_add=True)
    resolved = models.BooleanField("ko'rib chiqilgan", default=False)

    class Meta:
        ordering = ["resolved", "-created_at"]
        verbose_name = "shikoyat"
        verbose_name_plural = "shikoyatlar"

    def __str__(self):
        return f"{self.get_reason_display()}: {self.ad}"
