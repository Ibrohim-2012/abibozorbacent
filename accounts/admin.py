from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm

from .models import User


class CreateForm(AdminUserCreationForm):
    class Meta:
        model = User
        fields = ["phone", "email", "name"]


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    add_form = CreateForm
    list_display = ["name", "phone", "email", "region", "is_active", "created_at"]
    list_filter = ["is_active", "phone_verified", "email_verified", "marketing", "is_staff", "region"]
    search_fields = ["phone", "email", "name"]
    ordering = ["-created_at"]
    readonly_fields = ["created_at", "last_login"]
    fieldsets = [
        (None, {"fields": ["phone", "email", "password", "name", "region", "phone_verified", "email_verified", "marketing"]}),
        ("Huquqlar", {"fields": ["is_active", "is_staff", "is_superuser", "groups", "user_permissions"]}),
        ("Sanalar", {"fields": ["created_at", "last_login"]}),
    ]
    add_fieldsets = [(None, {"fields": ["phone", "email", "name", "usable_password", "password1", "password2"]})]
