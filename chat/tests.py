from django.core.cache import cache
from django.test import Client, TestCase

from accounts.models import User
from ads.models import Ad, Category

from .models import Chat, Message


class ChatTests(TestCase):
    def setUp(self):
        cache.clear()
        self.seller = User.objects.create(phone="+998901234567", name="Ali")
        self.buyer = User.objects.create(phone="+998907654321", name="Vali")
        self.stranger = User.objects.create(phone="+998901112233", name="Gani")
        self.ad = Ad.objects.create(
            owner=self.seller, category=Category.objects.get(slug="sport"), title="Velosiped",
            description="Yaxshi holatda, kam yurilgan", price=100, currency="USD", region="Toshkent",
            phone=self.seller.phone,
        )
        self.s, self.b, self.x = self.login(self.seller), self.login(self.buyer), self.login(self.stranger)

    def login(self, user):
        client = Client()
        client.force_login(user)
        return client

    def post(self, client, url, **data):
        return client.post(f"/api/chats/{url}", data, content_type="application/json")

    def open(self, client=None):
        r = self.post(client or self.b, "", ad=self.ad.id)
        self.assertIn(r.status_code, (200, 201), r.content)
        return r.json()["id"]

    def say(self, client, chat, status=201, **data):
        r = self.post(client, f"{chat}/messages/", **data)
        self.assertEqual(r.status_code, status, r.content)
        return r.json()

    def chats(self, client):
        return client.get("/api/chats/").json()["results"]

    def messages(self, client, chat, query=""):
        return client.get(f"/api/chats/{chat}/messages/{query}").json()

    def test_two_people_talk(self):
        chat = self.open()
        self.assertEqual(self.open(), chat)
        # bo'sh suhbat sotuvchiga ko'rinmaydi
        self.assertEqual((len(self.chats(self.b)), self.chats(self.s)), (1, []))
        first = self.say(self.b, chat, text="  Hali sotuvdami?  ")
        self.assertEqual((first["text"], first["mine"], first["offer"]), ("Hali sotuvdami?", True, None))

        [row] = self.chats(self.s)
        self.assertEqual((row["role"], row["unread"], row["other"]), ("seller", 1, {"id": self.buyer.id, "name": "Vali"}))
        self.assertEqual((row["ad"]["title"], row["last"]["mine"]), ("Velosiped", False))
        self.assertEqual(self.chats(self.b)[0]["unread"], 0)

        self.say(self.s, chat, text="Ha")
        self.assertEqual([(m["text"], m["mine"]) for m in self.messages(self.b, chat)["results"]],
                         [("Hali sotuvdami?", True), ("Ha", False)])
        self.assertEqual(self.chats(self.b)[0]["unread"], 1)

    def test_read_mark_only_moves_forward(self):
        chat = self.open()
        one = self.say(self.b, chat, text="1")["id"]
        two = self.say(self.b, chat, text="2")["id"]
        self.assertEqual(self.chats(self.s)[0]["unread"], 2)
        self.assertEqual(self.post(self.s, f"{chat}/read/", last=one).status_code, 204)
        self.assertEqual(self.chats(self.s)[0]["unread"], 1)
        # hali kelmagan xabarni oldindan o'qilgan qilib bo'lmaydi
        self.post(self.s, f"{chat}/read/", last=10**17)
        self.assertEqual(Chat.objects.get().seller_read, two)
        self.post(self.s, f"{chat}/read/", last=one)
        self.assertEqual(Chat.objects.get().seller_read, two)
        self.say(self.b, chat, text="3")
        self.assertEqual(self.chats(self.s)[0]["unread"], 1)

    def test_only_participants(self):
        chat = self.open()
        self.say(self.b, chat, text="sir")
        self.assertEqual(self.chats(self.x), [])
        self.assertEqual(self.x.get(f"/api/chats/{chat}/messages/").status_code, 404)
        self.say(self.x, chat, status=404, text="salom")
        self.assertEqual(self.post(self.x, f"{chat}/read/", last=999).status_code, 404)
        self.assertEqual(Message.objects.count(), 1)
        guest = Client()
        for r in (guest.get("/api/chats/"), guest.get(f"/api/chats/{chat}/messages/"), self.post(guest, "", ad=self.ad.id)):
            self.assertEqual(r.status_code, 401)

    def test_writing_needs_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.buyer)
        self.assertEqual(self.post(client, "", ad=self.ad.id).status_code, 403)

    def test_offer(self):
        chat = self.open()
        offer = self.say(self.b, chat, price=90)
        self.assertEqual(offer["offer"], {"price": 90, "currency": "USD"})
        self.assertEqual(self.say(self.s, chat, 400, price=95)["errors"], {"form": "offer_not_allowed"})
        for bad in ({}, {"price": 0}, {"price": "arzon"}, {"text": "   "}, {"text": "a" * 1001}, {"text": "a", "price": 1}):
            self.say(self.b, chat, 400, **bad)
        self.assertEqual(Message.objects.count(), 1)

    def test_own_inactive_and_deleted_ad(self):
        self.assertEqual(self.post(self.s, "", ad=self.ad.id).json()["errors"], {"form": "own_ad"})
        for bad in (10**6, "p1", ""):
            self.assertEqual(self.post(self.b, "", ad=bad).status_code, 404, bad)
        chat = self.open()
        self.say(self.b, chat, text="salom")
        Ad.objects.update(is_active=False)
        self.assertEqual(self.post(self.x, "", ad=self.ad.id).json()["errors"], {"form": "inactive"})
        # boshlangan suhbat davom etadi, faqat narx taklifi yo'q
        self.assertEqual(self.open(), chat)
        self.assertEqual(self.say(self.b, chat, 400, price=5)["errors"], {"form": "inactive"})
        self.say(self.s, chat, text="sotildi")
        self.ad.delete()
        self.assertIsNone(self.chats(self.b)[0]["ad"])
        self.say(self.b, chat, text="tushunarli")

    def test_limit_returns_latest(self):
        chat = self.open()
        for i in range(3):
            self.say(self.b, chat, text=str(i))
        page = self.messages(self.s, chat, "?limit=2")
        self.assertEqual(([m["text"] for m in page["results"]], page["more"]), (["1", "2"], True))
        self.assertFalse(self.messages(self.s, chat)["more"])

    def test_sending_is_limited_but_reading_is_not(self):
        chat = self.open()
        for _ in range(30):
            self.say(self.b, chat, text="a")
        self.assertEqual(self.say(self.b, chat, 429, text="a")["errors"], {"form": "throttled"})
        for _ in range(40):
            self.assertEqual(self.b.get(f"/api/chats/{chat}/messages/").status_code, 200)
        self.say(self.s, chat, text="boshqa odamga chegara tegmaydi")

    def test_account_deletion_removes_chats(self):
        self.say(self.b, self.open(), text="salom")
        self.buyer.delete()
        self.assertEqual((Chat.objects.count(), Message.objects.count()), (0, 0))
