from rest_framework import serializers

from accounts.serializers import PhoneField

from .models import Ad, Category, Report


class AdSerializer(serializers.ModelSerializer):
    category = serializers.SlugRelatedField(slug_field="slug", queryset=Category.objects.all())
    phone = PhoneField()
    seller = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()

    class Meta:
        model = Ad
        fields = [
            "id", "title", "description", "price", "currency", "negotiable", "condition", "category",
            "region", "district", "phone", "is_active", "is_vip", "is_top", "views", "created_at", "seller", "images",
        ]
        read_only_fields = ["is_vip", "is_top", "views", "created_at"]
        extra_kwargs = {"price": {"max_value": 999_999_999_999}}

    def get_seller(self, ad):
        return {"id": ad.owner_id, "name": ad.owner.name, "region": ad.owner.region}

    def get_images(self, ad):
        return [{"id": i.id, "url": i.file.url} for i in ad.images.all()]

    def to_representation(self, ad):
        data = super().to_representation(ad)
        request = self.context["request"]
        if ad.owner_id != request.user.id:
            # raqam alohida so'raladi (PhoneView): ro'yxatdan hammasini ko'chirib olib bo'lmasin
            del data["phone"], data["views"]
        return data

    def validate(self, data):
        category = data.get("category") or self.instance.category
        if not category.has_condition:
            data["condition"] = ""
        elif not data.get("condition", self.instance.condition if self.instance else ""):
            raise serializers.ValidationError({"condition": "Holatini tanlang"}, "required")
        return data


class ReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Report
        fields = ["reason", "comment"]
