from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("accounts.urls")),
    path("api/ads/", include("ads.urls")),
    path("api/chats/", include("chat.urls")),
    # e'lon rasmlari (ochiq ma'lumot). Yuqori yuklama bo'lsa, nginx yoki CDN orqali bering
    re_path(rf"^{settings.MEDIA_URL.lstrip('/')}(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]
