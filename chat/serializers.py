from rest_framework import serializers


def message_data(message, user):
    offer = {"price": message.price, "currency": message.currency} if message.price else None
    return {
        "id": message.id,
        "mine": message.sender_id == user.id,
        "text": message.text,
        "offer": offer,
        "created_at": message.created_at,
    }


def chat_data(chat, user, last=None, unread=0):
    buying = chat.buyer_id == user.id
    other = chat.seller if buying else chat.buyer
    ad = chat.ad
    if ad:
        image = next(iter(ad.images.all()), None)
        ad = {
            "id": ad.id, "title": ad.title, "price": ad.price, "currency": ad.currency,
            "is_active": ad.is_active, "image": image and image.file.url,
        }
    return {
        "id": chat.id,
        "role": "buyer" if buying else "seller",
        # telefon berilmaydi
        "other": {"id": other.id, "name": other.name},
        "ad": ad,
        "last": last and message_data(last, user),
        "unread": unread,
    }


class NewMessageSerializer(serializers.Serializer):
    """Matn yoki narx taklifi: bittasi."""

    text = serializers.CharField(max_length=1000, required=False)
    price = serializers.IntegerField(min_value=1, max_value=999_999_999_999, required=False)

    def validate(self, data):
        if ("text" in data) == ("price" in data):
            raise serializers.ValidationError("Matn yoki narx yuboring", "invalid")
        return data
