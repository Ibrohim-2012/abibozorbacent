"""Xaridor va sotuvchi yozishmasi. Admin panelga ataylab qo'shilmagan: xabarni faqat ishtirokchilar o'qiydi."""

from django.conf import settings
from django.db import models


class Chat(models.Model):
    # E'lon o'chsa ham yozishma qoladi
    ad = models.ForeignKey("ads.Ad", models.SET_NULL, null=True, related_name="chats")
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="chats_buying")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="chats_selling")
    # Har tomon o'qigan oxirgi xabarning id'si
    buyer_read = models.PositiveBigIntegerField(default=0)
    seller_read = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["ad", "buyer"], name="chat_once")]

    def read_field(self, user):
        return "buyer_read" if self.buyer_id == user.id else "seller_read"


class Message(models.Model):
    chat = models.ForeignKey(Chat, models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="+")
    # Narx taklifida matn bo'sh, narx va valyuta to'ladi
    text = models.CharField(max_length=1000, blank=True)
    price = models.PositiveBigIntegerField(null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
