from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from rest_framework import serializers

from .models import Region, User, clean_login, clean_phone, phone_validator


class PhoneField(serializers.CharField):
    def __init__(self, **kwargs):
        super().__init__(max_length=30, **kwargs)

    def to_internal_value(self, data):
        phone = clean_phone(super().to_internal_value(data))
        try:
            phone_validator(phone)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.message, "invalid") from e
        return phone


class LoginField(serializers.CharField):
    """Email yoki telefon raqami."""

    def __init__(self, **kwargs):
        super().__init__(max_length=254, **kwargs)

    def to_internal_value(self, data):
        login = clean_login(super().to_internal_value(data))
        try:
            (validate_email if "@" in login else phone_validator)(login)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.message, "invalid") from e
        return login


class PasswordField(serializers.CharField):
    """Bo'shliqlar kesilmaydi: " parol " va "parol" boshqa-boshqa parollar."""

    def __init__(self, **kwargs):
        super().__init__(max_length=128, trim_whitespace=False, write_only=True, **kwargs)


class NewPasswordField(PasswordField):
    def to_internal_value(self, data):
        password = super().to_internal_value(data)
        try:
            validate_password(password)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.messages[0], e.error_list[0].code) from e
        return password


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "phone", "email", "name", "region", "phone_verified", "email_verified"]
        read_only_fields = ["phone", "email", "phone_verified", "email_verified"]
        extra_kwargs = {"name": {"min_length": 2}}


class CodeSerializer(serializers.Serializer):
    login = LoginField()
    purpose = serializers.ChoiceField(["register", "reset"])


class RegisterSerializer(serializers.Serializer):
    login = LoginField()
    password = NewPasswordField()
    name = serializers.CharField(min_length=2, max_length=40)
    region = serializers.ChoiceField(Region.choices, required=False, allow_blank=True)
    accept_terms = serializers.BooleanField()
    marketing = serializers.BooleanField(default=False)
    # bo'sh bo'lsa: hamma maydon tekshiriladi va kod yuboriladi
    code = serializers.CharField(max_length=6, required=False)

    def validate_accept_terms(self, value):
        if not value:
            raise serializers.ValidationError("Shartlarga rozilik kerak", "required")
        return value


class ResetSerializer(serializers.Serializer):
    login = LoginField()
    code = serializers.CharField(max_length=6)
    password = NewPasswordField()


class LoginSerializer(serializers.Serializer):
    login = LoginField()
    password = PasswordField()


class PasswordSerializer(serializers.Serializer):
    current = PasswordField()
    new = NewPasswordField()
