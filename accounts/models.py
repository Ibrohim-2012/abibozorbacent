import re

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


class Region(models.TextChoices):
    """Qiymatlar frontend'dagi src/lib/data.ts bilan bir xil."""

    TOSHKENT = "Toshkent"
    ANDIJON = "Andijon"
    BUXORO = "Buxoro"
    FARGONA = "Farg'ona", "Farg'ona"
    JIZZAX = "Jizzax"
    NAMANGAN = "Namangan"
    NAVOIY = "Navoiy"
    QASHQADARYO = "Qashqadaryo"
    QORAQALPOGISTON = "Qoraqalpog'iston", "Qoraqalpog'iston"
    SAMARQAND = "Samarqand"
    SIRDARYO = "Sirdaryo"
    SURXONDARYO = "Surxondaryo"
    TOSHKENT_VILOYATI = "Toshkent viloyati", "Toshkent viloyati"
    XORAZM = "Xorazm"


phone_validator = RegexValidator(r"^\+998[0-9]{9}\Z", "Raqam +998901234567 ko'rinishida bo'lsin", "phone")


def clean_phone(value):
    """"90 123-45-67" yoki "998901234567" -> "+998901234567" """
    digits = re.sub(r"[^0-9]", "", value)
    return "+" + ("998" + digits if len(digits) == 9 else digits)


def clean_login(value):
    """Email yoki telefon: ikkalasi ham bir xil ko'rinishga keltiriladi."""
    return value.strip().lower() if "@" in value else clean_phone(value)


def by_login(value):
    """User.objects.filter(**by_login(x))"""
    value = clean_login(value)
    return {"email": value} if "@" in value else {"phone": value}


class UserManager(BaseUserManager):
    def create_user(self, phone=None, password=None, **fields):
        if fields.get("email"):
            fields["email"] = fields["email"].strip().lower()
        user = self.model(phone=clean_phone(phone) if phone else None, **fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **fields):
        return self.create_user(phone, password, is_staff=True, is_superuser=True, **fields)

    def get_by_natural_key(self, phone):
        return self.get(**by_login(phone))


class User(AbstractBaseUser, PermissionsMixin):
    # Telefon yoki email, kamida bittasi bo'ladi (pastdagi cheklov)
    phone = models.CharField("telefon", max_length=13, unique=True, null=True, blank=True, validators=[phone_validator])
    email = models.EmailField("email", unique=True, null=True, blank=True)
    phone_verified = models.BooleanField("raqam tasdiqlangan", default=False)
    email_verified = models.BooleanField("email tasdiqlangan", default=False)
    marketing = models.BooleanField("yangiliklarga rozi", default=False)
    name = models.CharField("ism", max_length=40)
    region = models.CharField("viloyat", max_length=20, choices=Region, blank=True)
    is_active = models.BooleanField("faol", default=True)
    is_staff = models.BooleanField("admin panelga kira oladi", default=False)
    created_at = models.DateTimeField("ro'yxatdan o'tgan", default=timezone.now, editable=False)

    objects = UserManager()

    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        verbose_name = "foydalanuvchi"
        verbose_name_plural = "foydalanuvchilar"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(phone__isnull=False) | models.Q(email__isnull=False),
                name="user_phone_or_email",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.phone or self.email})"
