import uuid
from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps
from rest_framework.exceptions import ValidationError

MAX_COUNT = 6
MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000
MAX_SIDE = 1600


def clean_image(upload):
    """Rasmni qaytadan JPEG qilib yozadi: joylashuv (GPS) ma'lumoti va rasm ichiga yashirilgan narsa qolmaydi."""
    if upload.size > MAX_BYTES:
        raise ValidationError({"images": "Rasm 10 MB dan katta"}, "image_too_large")
    try:
        img = Image.open(upload, formats=["JPEG", "PNG", "WEBP"])
        if img.width * img.height > MAX_PIXELS:
            raise ValidationError({"images": "Rasm o'lchami juda katta"}, "image_too_large")
        img = ImageOps.exif_transpose(img)
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        rgba = img.convert("RGBA")
        flat = Image.new("RGB", rgba.size, "white")
        flat.paste(rgba, mask=rgba.getchannel("A"))
        out = BytesIO()
        flat.save(out, "JPEG", quality=85, optimize=True)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise ValidationError({"images": "Rasm ochilmadi"}, "invalid_image") from e
    return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.jpg")


def read_order(ad, order, uploads):
    """
    order: "12,new,7" — 12 va 7 e'londagi rasmlar, "new" navbatdagi yangi fayl. Birinchisi asosiy.
    [AdImage | ContentFile, ...] qaytaradi.
    """
    tokens = [t for t in order.split(",") if t]
    if len(tokens) > MAX_COUNT:
        raise ValidationError({"images": f"Ko'pi bilan {MAX_COUNT} ta rasm"}, "too_many_images")
    current = {str(i.id): i for i in ad.images.all()} if ad else {}
    kept = [t for t in tokens if t != "new"]
    if len(set(kept)) != len(kept) or not current.keys() >= set(kept) or len(tokens) - len(kept) != len(uploads):
        raise ValidationError({"images": "Rasmlar tartibi noto'g'ri"}, "invalid")
    files = iter([clean_image(f) for f in uploads])
    return [next(files) if t == "new" else current[t] for t in tokens]


def save_images(ad, images):
    keep = [i.id for i in images if not isinstance(i, ContentFile)]
    for old in ad.images.exclude(id__in=keep):
        old.delete()
    for position, image in enumerate(images):
        if isinstance(image, ContentFile):
            ad.images.create(file=image, position=position)
        elif image.position != position:
            image.position = position
            image.save(update_fields=["position"])
