import re
import shutil
import tempfile
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
from PIL import Image

from accounts.models import Region, User

from .models import Ad, AdImage, Category, Favorite, Report, SavedSearch

FRONT_DATA = Path(settings.BASE_DIR).parent / "src/lib/data.ts"


class ModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("901234567", "bozor-2026", name="Ali")
        self.fields = dict(
            owner=self.user, category=Category.objects.get(slug="sport"), title="Velosiped",
            description="Yaxshi holatda, kam yurilgan", price=10, region="Toshkent", phone=self.user.phone,
        )

    def refused(self, create):
        with self.assertRaises(IntegrityError), transaction.atomic():
            create()

    def test_database_refuses_bad_rows(self):
        ad = Ad.objects.create(**self.fields)
        self.refused(lambda: Ad.objects.create(**{**self.fields, "price": 0}))
        Favorite.objects.create(user=self.user, ad=ad)
        self.refused(lambda: Favorite.objects.create(user=self.user, ad=ad))
        SavedSearch.objects.create(user=self.user, query="q=iphone", label="iphone")
        self.refused(lambda: SavedSearch.objects.create(user=self.user, query="q=iphone", label="boshqa"))
        self.refused(lambda: User.objects.create_user("+998901234567", "x", name="Vali"))


class SameAsFrontendTests(TestCase):
    """Kategoriya va viloyatlar ikki joyda yozilgan: biri o'zgarib, ikkinchisi unutilmasin."""

    def test_lists_match(self):
        # Frontend alohida repoda: fayl bo'lmasa bu tekshiruv o'tkazib yuboriladi
        if not FRONT_DATA.exists():
            self.skipTest("frontend data.ts bu repoda yo'q")
        text = FRONT_DATA.read_text()
        cats = re.findall(r'name: "([^"]+)", slug: "([^"]+)"(, noCondition: true)?', text)
        self.assertEqual(
            [(n, s, not c) for n, s, c in cats],
            list(Category.objects.values_list("name_uz", "slug", "has_condition")),
        )
        block = re.search(r"export const regions = \[(.*?)\];", text, re.S)[1]
        self.assertEqual(re.findall(r'"([^"]+)"', block), Region.values)
        self.assertIn(f"USD_RATE = {settings.USD_RATE};", text)


MEDIA = tempfile.mkdtemp()


def picture(kind="PNG", size=(40, 30), name="a.png", **save):
    out = BytesIO()
    Image.new("RGB", size, "red").save(out, kind, **save)
    return SimpleUploadedFile(name, out.getvalue())


@override_settings(MEDIA_ROOT=MEDIA)
class ApiBase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.ali = User.objects.create(phone="+998901234567", name="Ali", region="Xorazm")
        self.vali = User.objects.create(phone="+998907654321", name="Vali")
        self.client.force_login(self.ali)
        self.other = Client()
        self.other.force_login(self.vali)
        self.guest = Client()

    form = {
        "title": "Yo'l velosipedi", "description": "Yaxshi holatda, kam yurilgan", "price": "100", "currency": "USD",
        "condition": "Yangi", "category": "sport", "region": "Toshkent", "district": "Chilonzor", "phone": "90 111 22 33",
        "negotiable": "true",
    }

    def add(self, *files, client=None, **extra):
        data = {**self.form, "order": ",".join(["new"] * len(files)), "images": list(files), **extra}
        return (client or self.client).post("/api/ads/", data)

    def edit(self, pk, client=None, **data):
        body = encode_multipart(BOUNDARY, data)
        return (client or self.client).patch(f"/api/ads/{pk}/", body, content_type=MULTIPART_CONTENT)

    def errors(self, response, status=400):
        self.assertEqual(response.status_code, status, response.content)
        return response.json()["errors"]

    def found(self, query=""):
        r = self.guest.get(f"/api/ads/?{query}")
        self.assertEqual(r.status_code, 200, query)
        return [a["title"] for a in r.json()["results"]]


class PublishTests(ApiBase):
    def test_publish_shows_to_everyone_without_phone(self):
        r = self.add(picture())
        self.assertEqual(r.status_code, 201, r.content)
        mine = r.json()
        self.assertEqual((mine["phone"], mine["views"], mine["negotiable"]), ("+998901112233", 0, True))
        self.assertEqual(mine["seller"], {"id": self.ali.id, "name": "Ali", "region": "Xorazm"})
        for url in (f"/api/ads/{mine['id']}/", "/api/ads/", f"/api/ads/?ids={mine['id']}"):
            body = self.guest.get(url).json()
            ad = body["results"][0] if "results" in body else body
            self.assertEqual(ad["title"], "Yo'l velosipedi")
            self.assertFalse({"phone", "views"} & ad.keys(), url)
        self.assertEqual(self.guest.get(f"/api/ads/{mine['id']}/phone/").json(), {"phone": "+998901112233"})

    def test_guest_cannot_publish(self):
        self.assertEqual(self.errors(self.add(client=self.guest), 401), {"form": "not_authenticated"})

    def test_all_errors_together_and_nothing_saved(self):
        r = self.client.post("/api/ads/", {"title": "abc", "price": "0", "phone": "1", "category": "yoq"})
        self.assertEqual(self.errors(r), {
            "title": "min_length", "description": "required", "price": "min_value", "phone": "invalid",
            "category": "does_not_exist", "region": "required",
        })
        self.assertEqual(self.errors(self.add(condition="")), {"condition": "required"})
        self.assertFalse(Ad.objects.exists())

    def test_condition_is_dropped_where_it_has_no_meaning(self):
        self.assertEqual(self.add(category="ish").json()["condition"], "")

    def test_owner_cannot_set_vip_views_or_owner(self):
        ad = Ad.objects.get(pk=self.add(is_vip="true", is_top="true", views="999", owner=self.vali.id).json()["id"])
        self.assertEqual((ad.is_vip, ad.is_top, ad.views, ad.owner), (False, False, 0, self.ali))

    def test_publish_limit(self):
        for _ in range(30):
            self.assertEqual(self.add().status_code, 201)
        self.assertEqual(self.errors(self.add(), 429), {"form": "throttled"})
        self.assertEqual(self.add(client=self.other).status_code, 201)


class ImageTests(ApiBase):
    def files(self):
        return sorted(p.name for p in Path(MEDIA).rglob("*.jpg"))

    def test_reencoded_small_and_without_exif(self):
        exif = Image.Exif()
        exif[0x010E] = "maxfiy-joy"
        url = self.add(picture("JPEG", (3000, 1500), "x.php", exif=exif)).json()["images"][0]["url"]
        self.assertRegex(url, r"^/media/ads/\d{4}/\d{2}/[0-9a-f]{32}\.jpg$")
        path = Path(MEDIA) / url.removeprefix("/media/")
        self.assertNotIn(b"maxfiy-joy", path.read_bytes())
        with Image.open(path) as img:
            self.assertEqual((img.format, img.size), ("JPEG", (1600, 800)))

    def test_bad_files_refused(self):
        html = SimpleUploadedFile("a.jpg", b"<script>alert(1)</script>")
        self.assertEqual(self.errors(self.add(picture(), html)), {"images": "invalid_image"})
        self.assertEqual(self.errors(self.add(picture("GIF", name="a.gif"))), {"images": "invalid_image"})
        whole = picture("PNG", (300, 300)).read()
        self.assertEqual(self.errors(self.add(SimpleUploadedFile("a.png", whole[: len(whole) // 2]))), {"images": "invalid_image"})
        self.assertEqual(self.errors(self.add(*[picture() for _ in range(7)])), {"images": "too_many_images"})
        self.assertFalse(Ad.objects.exists())

    def test_reorder_add_and_remove(self):
        ad = self.add(picture(), picture(), picture()).json()
        a, b, c = [i["id"] for i in ad["images"]]
        r = self.edit(ad["id"], order=f"{c},new,{a}", images=[picture()])
        ids = [i["id"] for i in r.json()["images"]]
        self.assertEqual((ids[0], ids[2], len(ids)), (c, a, 3))
        self.assertFalse(AdImage.objects.filter(id=b).exists())
        # tartib yuborilmasa rasmlar tegilmaydi, bo'sh yuborilsa hammasi olinadi
        self.assertEqual([i["id"] for i in self.edit(ad["id"], title="Boshqa sarlavha").json()["images"]], ids)
        self.assertEqual(self.edit(ad["id"], order="").json()["images"], [])

    def test_cannot_take_images_of_another_ad(self):
        theirs = self.add(picture(), client=self.other).json()["images"][0]["id"]
        mine = self.add(picture()).json()
        own = mine["images"][0]["id"]
        for order in (f"{theirs}", f"{own},{own}", "new", "abc"):
            self.assertEqual(self.errors(self.edit(mine["id"], order=order)), {"images": "invalid"}, order)

    def test_files_go_with_ad_and_account(self):
        before = self.files()
        with self.captureOnCommitCallbacks(execute=True):
            ad = self.add(picture(), picture()).json()
            self.add(picture())
        self.assertEqual(len(self.files()), len(before) + 3)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.delete(f"/api/ads/{ad['id']}/").status_code, 204)
        self.assertEqual(len(self.files()), len(before) + 1)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.delete("/api/auth/me/", content_type="application/json")
        self.assertEqual(self.files(), before)


class OwnerTests(ApiBase):
    def test_only_owner_changes_ad(self):
        pk = self.add().json()["id"]
        for client, status in ((self.other, 404), (self.guest, 401)):
            self.assertEqual(self.edit(pk, client, title="Buzildi buzildi").status_code, status)
            self.assertEqual(client.delete(f"/api/ads/{pk}/").status_code, status)
        self.assertEqual(Ad.objects.get().title, "Yo'l velosipedi")
        r = self.edit(pk, title="Tog' velosipedi", price="55")
        self.assertEqual((r.json()["title"], r.json()["price"]), ("Tog' velosipedi", 55))
        self.assertEqual(self.found("q=tog'"), ["Tog' velosipedi"])

    def test_paused_ad_leaves_search_and_hides_phone(self):
        pk = self.add().json()["id"]
        r = self.client.patch(f"/api/ads/{pk}/", {"is_active": False}, content_type="application/json")
        self.assertFalse(r.json()["is_active"])
        self.assertEqual(self.found(), [])
        self.assertEqual(self.guest.get("/api/ads/counts/").json()["sport"], 0)
        self.assertEqual(self.guest.get(f"/api/ads/{pk}/phone/").status_code, 404)
        self.assertFalse(self.guest.get(f"/api/ads/{pk}/").json()["is_active"])
        self.assertEqual(len(self.client.get("/api/ads/mine/").json()["results"]), 1)
        self.assertEqual(self.other.get("/api/ads/mine/").json()["results"], [])

    def test_views_count_people_not_reloads(self):
        pk = self.add().json()["id"]
        for client in (self.client, self.guest, self.guest, self.other, self.other):
            self.assertEqual(client.post(f"/api/ads/{pk}/view/").status_code, 204)
        self.assertEqual(self.client.get(f"/api/ads/{pk}/").json()["views"], 2)

    def test_report_reaches_admin(self):
        pk = self.add().json()["id"]
        send = lambda c, reason: c.post(f"/api/ads/{pk}/report/", {"reason": reason}, content_type="application/json")
        self.assertEqual(self.errors(send(self.guest, "yoq")), {"reason": "invalid_choice"})
        for client, reason in ((self.guest, "firib"), (self.other, "firib"), (self.other, "sotilgan")):
            self.assertEqual(send(client, reason).status_code, 204)
        self.assertEqual(set(Report.objects.values_list("user", "reason")), {(None, "firib"), (self.vali.id, "sotilgan")})


class SearchTests(ApiBase):
    def setUp(self):
        super().setUp()

        def make(title, price, currency="UZS", cat="sport", owner=self.ali, **extra):
            return Ad.objects.create(**{
                "owner": owner, "category": Category.objects.get(slug=cat), "title": title, "price": price,
                "currency": currency, "description": "Tavsif matni shu yerda", "region": "Toshkent",
                "phone": "+998901112233", "condition": "Yangi", **extra,
            })

        make("Горный Велосипед", 1_000_000)
        make("Gʻildirak to’plami", 100, "USD", owner=self.vali, region="Xorazm")
        make("Ofis stoli", 2_000_000, cat="uy-va-bog", condition="Ishlatilgan", is_vip=True)

    def test_filters(self):
        bike, wheel, desk = "Горный Велосипед", "Gʻildirak to’plami", "Ofis stoli"
        for query, expected in {
            "": [desk, wheel, bike],
            "q=велосипед": [bike],
            "q=СПОРТ": [wheel, bike],
            "q=g'ildirak to`plami": [wheel],
            "q=ofis yoq": [],
            "q=%25": [],
            "q=%00ofis": [desk],
            "cat=uy-va-bog": [desk],
            "cat=yoq": [],
            "region=Xorazm": [wheel],
            "condition=Ishlatilgan": [desk],
            "tag=vip": [desk],
            f"seller={self.vali.id}": [wheel],
            "seller=s1": [],
            "sort=cheap": [bike, wheel, desk],
            "sort=expensive": [desk, wheel, bike],
            "min=1100000&max=1300000": [wheel],
            "min=80&max=100&cur=USD": [wheel, bike],
        }.items():
            self.assertEqual(self.found(query), expected, query)

    def test_garbage_does_not_break(self):
        for query in ("page=-1", "page=abc", "limit=99999", "min=-5&max=abc", "min=" + "9" * 40, "seller=" + "9" * 40,
                      "since=2026-99-99T00:00:00Z", "since=abc", "sort=yoq", "min=²"):
            self.assertEqual(len(self.found(query)), 3 if "seller" not in query else 0, query)
        self.assertEqual(self.found("ids=abc,," + "9" * 40), [])
        self.assertEqual(self.guest.get(f"/api/ads/{'9' * 40}/").status_code, 404)

    def test_pages_and_fresh(self):
        first = self.guest.get("/api/ads/?limit=2").json()
        last = self.guest.get("/api/ads/?limit=2&page=2").json()
        self.assertEqual((first["count"], first["more"], len(first["results"])), (3, True, 2))
        self.assertEqual((last["more"], len(last["results"])), (False, 1))
        moment = Ad.objects.order_by("created_at")[1].created_at.isoformat().replace("+00:00", "Z")
        self.assertEqual(self.guest.get(f"/api/ads/?since={moment}").json()["fresh"], 1)

    def test_query_count_does_not_grow_with_ads(self):
        with self.assertNumQueries(3):
            self.guest.get("/api/ads/")


class CyrillicSearchTests(TestCase):
    """Ruscha so'rov lotin yozilgan e'lonni topishi kerak."""

    def test_russian_query_finds_latin_ad(self):
        from .models import normalize
        self.assertEqual(normalize("Квартира"), normalize("kvartira"))
        self.assertEqual(normalize("ташкент"), "toshkent")
        self.assertEqual(normalize("O‘zbek"), "o'zbek")
        self.assertEqual(normalize("Ташкент"), normalize("Toshkent"))
