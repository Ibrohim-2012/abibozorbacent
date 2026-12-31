from django.core.exceptions import ValidationError


class MixedPasswordValidator:
    """Katta harf, kichik harf va raqam. Saytdagi ro'yxat (kirish sahifasi) bilan bir xil bo'lsin."""

    def validate(self, password, user=None):
        checks = (str.isupper, str.islower, str.isdigit)
        if not all(any(check(c) for c in password) for check in checks):
            raise ValidationError("Parolda katta harf, kichik harf va raqam bo'lsin", "password_weak")

    def get_help_text(self):
        return "Katta harf, kichik harf va raqam"
