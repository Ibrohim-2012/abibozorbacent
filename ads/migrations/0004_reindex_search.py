from django.db import migrations

from ads.models import normalize


def reindex(apps, schema_editor):
    Ad = apps.get_model("ads", "Ad")
    for ad in Ad.objects.select_related("category").iterator():
        c = ad.category
        text = normalize(f"{ad.title} {ad.description} {c.name_uz} {c.name_ru}")
        Ad.objects.filter(pk=ad.pk).update(search_text=text)


class Migration(migrations.Migration):

    dependencies = [
        ("ads", "0003_ad_search_text"),
    ]

    operations = [
        migrations.RunPython(reindex, migrations.RunPython.noop),
    ]
