from django.db import migrations

# slug, uz, ru, holati so'raladimi. Tartib va slug'lar src/lib/data.ts bilan bir xil
CATEGORIES = [
    ("elektronika", "Elektronika", "Электроника", True),
    ("transport", "Transport", "Транспорт", True),
    ("kochmas-mulk", "Ko'chmas mulk", "Недвижимость", True),
    ("kiyim", "Kiyim-kechak", "Одежда", True),
    ("uy-va-bog", "Uy va bog'", "Дом и сад", True),
    ("ish", "Ish o'rinlari", "Работа", False),
    ("bolalar", "Bolalar dunyosi", "Детский мир", True),
    ("sport", "Sport", "Спорт", True),
    ("hayvonlar", "Hayvonlar", "Животные", False),
    ("xizmatlar", "Xizmatlar", "Услуги", False),
    ("gozallik", "Go'zallik", "Красота", True),
    ("hobbi", "Hobbi", "Хобби", True),
]


def add(apps, schema_editor):
    Category = apps.get_model("ads", "Category")
    for order, (slug, uz, ru, has_condition) in enumerate(CATEGORIES, 1):
        Category.objects.get_or_create(
            slug=slug, defaults={"name_uz": uz, "name_ru": ru, "has_condition": has_condition, "order": order}
        )


class Migration(migrations.Migration):
    dependencies = [("ads", "0001_initial")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
