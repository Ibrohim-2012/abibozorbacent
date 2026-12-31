from django.contrib import admin

from .models import Ad, AdImage, Category, Report


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name_uz", "name_ru", "slug", "has_condition", "order"]
    list_editable = ["order"]


class ImageInline(admin.TabularInline):
    model = AdImage
    extra = 0


@admin.register(Ad)
class AdAdmin(admin.ModelAdmin):
    list_display = ["title", "price", "currency", "category", "region", "owner", "is_active", "created_at"]
    list_filter = ["is_active", "is_vip", "is_top", "category", "region"]
    list_select_related = ["category", "owner"]
    search_fields = ["title", "owner__phone", "phone"]
    autocomplete_fields = ["owner"]
    readonly_fields = ["views", "created_at", "updated_at"]
    inlines = [ImageInline]


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ["ad", "reason", "comment", "user", "created_at", "resolved"]
    list_filter = ["resolved", "reason"]
    list_editable = ["resolved"]
    list_select_related = ["ad", "user"]
    raw_id_fields = ["ad", "user"]
