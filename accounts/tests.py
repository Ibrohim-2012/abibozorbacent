from unittest.mock import patch

from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from ads.models import Ad, Category

from .api import IpThrottle
from .models import User, clean_phone

PHONE = "+998901234567"
PASSWORD = "Bozor-2026"
NEW = "Yangi-parol-7"
EMAIL = "ali@example.com"


class Base(TestCase):
    def setUp(self):
        cache.clear()

    def send(self, path, data=None, method="post", client=None, **extra):
        return getattr(client or self.client, method)(
            f"/api/auth/{path}/", data or {}, content_type="application/json", **extra
        )

    def make_user(self, phone=PHONE, **fields):
        return User.objects.create_user(phone, PASSWORD, name="Ali", **fields)

    def login(self, client=None, phone=PHONE, password=PASSWORD, **extra):
        return self.send("login", {"login": phone, "password": password}, client=client, **extra)

    def post_code(self, path, data):
        """So'rov kod yuborsa, (javob, kod) qaytaradi."""
        with patch("accounts.delivery.send") as send:
            response = self.send(path, data)
        return response, send.call_args.args[1] if send.called else None

    def register(self, data):
        response, code = self.post_code("register", data)
        self.assertEqual(response.status_code, 204, response.content)
        return self.send("register", {**data, "code": code})

    def me(self, client=None):
        return (client or self.client).get("/api/auth/me/").json()["user"]

    def assertErrors(self, response, status, errors):
        self.assertEqual((response.status_code, response.json()), (status, {"errors": errors}))


class RegisterTests(Base):
    data = {"login": "90 123-45-67", "password": PASSWORD, "name": " Ali ", "region": "Farg'ona", "accept_terms": True}

    def test_code_first_then_hashed_account_and_login(self):
        r, code = self.post_code("register", self.data)
        self.assertEqual((r.status_code, len(code), User.objects.count()), (204, 6, 0))
        r = self.send("register", {**self.data, "code": code})
        self.assertEqual(r.status_code, 201, r.content)
        user = User.objects.get()
        expected = {
            "id": user.id, "phone": PHONE, "email": None, "name": "Ali", "region": "Farg'ona",
            "phone_verified": True, "email_verified": False,
        }
        self.assertEqual(r.json(), {"user": expected})
        self.assertEqual(self.me(), expected)
        self.assertNotIn(PASSWORD, user.password)
        self.assertTrue(user.check_password(PASSWORD))

    def test_email_account_and_login_in_any_case(self):
        r = self.register({**self.data, "login": " Ali@Example.COM ", "marketing": True})
        self.assertEqual(r.status_code, 201, r.content)
        user = User.objects.get()
        self.assertEqual((user.email, user.phone, user.email_verified, user.marketing), (EMAIL, None, True, True))
        self.send("logout")
        self.assertEqual(self.login(phone="ALI@example.com").status_code, 200)

    def test_two_email_accounts_do_not_clash_on_empty_phone(self):
        for email in (EMAIL, "vali@example.com"):
            self.assertEqual(self.register({**self.data, "login": email}).status_code, 201)
            self.send("logout")

    def test_taken_in_any_format(self):
        self.make_user(email=EMAIL)
        for login_ in ("901234567", "998901234567", "+998 (90) 123-45-67", "ALI@EXAMPLE.COM"):
            self.assertErrors(self.send("register", {**self.data, "login": login_}), 400, {"login": "taken"})
        self.assertEqual(User.objects.count(), 1)

    def test_all_field_errors_come_together_and_no_code_is_sent(self):
        bad = {"login": "123", "password": "abc", "name": "A", "region": "Mars", "accept_terms": False}
        r, code = self.post_code("register", bad)
        self.assertErrors(r, 400, {
            "login": "invalid", "password": "password_too_short", "name": "min_length",
            "region": "invalid_choice", "accept_terms": "required",
        })
        self.assertIsNone(code)
        r = self.send("register")
        self.assertErrors(r, 400, {"login": "required", "password": "required", "name": "required", "accept_terms": "required"})

    def test_weak_passwords_refused(self):
        for password, code in (
            ("Ab1", "password_too_short"), ("Password1", "password_too_common"),
            ("kichikharf123", "password_weak"), ("KATTAHARF123", "password_weak"), ("RaqamYoqParol", "password_weak"),
        ):
            self.assertErrors(self.send("register", {**self.data, "password": password}), 400, {"password": code})

    def test_wrong_code_five_times_burns_it(self):
        r, code = self.post_code("register", self.data)
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(4):
            self.assertErrors(self.send("register", {**self.data, "code": wrong}), 400, {"code": "wrong_code"})
        self.assertErrors(self.send("register", {**self.data, "code": wrong}), 400, {"code": "code_expired"})
        self.assertErrors(self.send("register", {**self.data, "code": code}), 400, {"code": "code_expired"})
        self.assertFalse(User.objects.exists())

    def test_new_code_gets_new_tries(self):
        r, code = self.post_code("register", self.data)
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.send("register", {**self.data, "code": wrong})
        cache.delete(f"code-wait:{PHONE}")
        self.assertEqual(self.register(self.data).status_code, 201)

    def test_code_works_only_for_its_own_number(self):
        r, code = self.post_code("register", self.data)
        r = self.send("register", {**self.data, "login": "907654321", "code": code})
        self.assertErrors(r, 400, {"code": "code_expired"})

    def test_code_cannot_be_resent_at_once(self):
        self.post_code("register", self.data)
        r, code = self.post_code("register", self.data)
        self.assertErrors(r, 429, {"form": "code_wait"})
        self.assertIsNone(code)

    def test_not_sent_without_provider_outside_debug(self):
        with self.settings(DEBUG=False, ESKIZ_EMAIL=""):
            self.assertErrors(self.send("register", self.data), 400, {"form": "send_failed"})

    def test_cannot_make_self_admin(self):
        self.register({**self.data, "is_staff": True, "is_superuser": True, "email_verified": True})
        user = User.objects.get()
        self.assertFalse(user.is_staff or user.is_superuser or user.email_verified)


class ResetTests(Base):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()

    def ask(self, login_=PHONE):
        return self.post_code("code", {"login": login_, "purpose": "reset"})

    def test_new_password_logs_in_and_ends_other_sessions(self):
        other = Client()
        self.login(other)
        r, code = self.ask("90 123 45 67")
        self.assertEqual(r.status_code, 204)
        r = self.send("reset", {"login": PHONE, "code": code, "password": NEW})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.me()["id"], self.user.id)
        self.assertIsNone(self.me(other))
        self.assertEqual(self.login(other).status_code, 400)
        self.assertEqual(self.login(other, password=NEW).status_code, 200)
        self.assertErrors(self.send("reset", {"login": PHONE, "code": code, "password": NEW}), 400, {"code": "code_expired"})

    def test_unknown_number_answers_the_same_without_sending(self):
        r, code = self.ask("907654321")
        self.assertEqual((r.status_code, code), (204, None))

    def test_weak_password_does_not_burn_the_code(self):
        r, code = self.ask()
        self.assertErrors(self.send("reset", {"login": PHONE, "code": code, "password": "abc"}), 400, {"password": "password_too_short"})
        self.assertEqual(self.send("reset", {"login": PHONE, "code": code, "password": NEW}).status_code, 200)

    def test_blocked_user_cannot_reset(self):
        r, code = self.ask()
        User.objects.update(is_active=False)
        self.assertErrors(self.send("reset", {"login": PHONE, "code": code, "password": NEW}), 400, {"code": "code_expired"})


class LoginTests(Base):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()

    def test_login_and_logout(self):
        self.assertIsNone(self.me())
        self.assertEqual(self.login(phone="901234567").status_code, 200)
        self.assertEqual(self.me()["id"], self.user.id)
        self.assertEqual(self.send("logout").status_code, 204)
        self.assertIsNone(self.me())

    def test_unknown_phone_wrong_password_and_blocked_user_look_the_same(self):
        wrong = {"form": "wrong_credentials"}
        self.assertErrors(self.login(password="boshqa-parol"), 400, wrong)
        self.assertErrors(self.login(phone="907654321"), 400, wrong)
        User.objects.update(is_active=False)
        self.assertErrors(self.login(), 400, wrong)

    def test_spaces_in_password_matter(self):
        self.assertEqual(self.login(password=f" {PASSWORD}").status_code, 400)

    def test_blocking_user_ends_open_session(self):
        self.login()
        User.objects.update(is_active=False)
        self.assertIsNone(self.me())

    def test_ten_failures_stop_that_ip_but_not_the_owner(self):
        for _ in range(10):
            self.assertEqual(self.login(password="xato-parol").status_code, 400)
        r = self.login()
        self.assertErrors(r, 429, {"form": "throttled"})
        self.assertEqual(r["Retry-After"], "900")
        self.assertEqual(self.login(REMOTE_ADDR="10.0.0.2").status_code, 200)

    def test_success_resets_the_count(self):
        for _ in range(9):
            self.login(password="xato-parol")
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.login(password="xato-parol").status_code, 400)
        self.assertEqual(self.login().status_code, 200)

    def test_forged_forwarded_header_does_not_bypass_limit(self):
        for i in range(10):
            self.login(password="xato-parol", HTTP_X_FORWARDED_FOR=f"1.1.1.{i}")
        self.assertEqual(self.login(HTTP_X_FORWARDED_FOR="9.9.9.9").status_code, 429)

    def test_ip_rate_limit(self):
        with patch.object(IpThrottle, "THROTTLE_RATES", {"login": "2/hour", "register": "2/hour"}):
            codes = [self.login().status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])


class CsrfTests(Base):
    def test_login_needs_token_from_me(self):
        self.make_user()
        client = Client(enforce_csrf_checks=True)
        self.assertErrors(self.login(client), 403, {"form": "permission_denied"})
        client.get("/api/auth/me/")
        token = client.cookies["csrftoken"].value
        self.assertEqual(self.login(client, HTTP_X_CSRFTOKEN=token).status_code, 200)
        self.assertEqual(self.send("me", method="delete", client=client).status_code, 403)
        self.assertTrue(User.objects.exists())


class AccountTests(Base):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()

    def test_guest_gets_401(self):
        for path, method in (("logout", "post"), ("password", "post"), ("me", "patch"), ("me", "delete")):
            self.assertErrors(self.send(path, method=method), 401, {"form": "not_authenticated"})

    def test_edit_profile_but_not_phone(self):
        self.login()
        r = self.send("me", {"name": "Vali", "region": "Xorazm", "phone": "+998900000000", "phone_verified": True}, "patch")
        self.assertEqual(r.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(
            (self.user.name, self.user.region, self.user.phone, self.user.phone_verified),
            ("Vali", "Xorazm", PHONE, False),
        )

    def test_password_change_keeps_this_device_only(self):
        other = Client()
        self.login()
        self.login(other)
        self.assertErrors(self.send("password", {"current": "xato", "new": NEW}), 400, {"current": "wrong_password"})
        self.assertErrors(self.send("password", {"current": PASSWORD, "new": "abc"}), 400, {"new": "password_too_short"})
        self.assertEqual(self.send("password", {"current": PASSWORD, "new": NEW}).status_code, 204)
        self.assertIsNotNone(self.me())
        self.assertIsNone(self.me(other))
        self.assertEqual(self.login(other).status_code, 400)
        self.assertEqual(self.login(other, password=NEW).status_code, 200)

    def test_delete_account_removes_own_ads_only(self):
        neighbour = self.make_user("907654321")
        for owner in (self.user, neighbour):
            Ad.objects.create(
                owner=owner, category=Category.objects.get(slug="sport"), title="Velosiped",
                description="Yaxshi holatda, kam yurilgan", price=1, region="Toshkent", phone=PHONE,
            )
        self.login()
        self.assertEqual(self.send("me", method="delete").status_code, 204)
        self.assertIsNone(self.me())
        self.assertEqual([u.id for u in User.objects.all()], [neighbour.id])
        self.assertEqual([a.owner_id for a in Ad.objects.all()], [neighbour.id])


class AdminTests(Base):
    def test_pages_open_and_user_can_be_added(self):
        admin = User.objects.create_superuser("901234567", PASSWORD, name="Admin")
        # admin panelga raqamni istalgan ko'rinishda yozib kirsa bo'ladi
        self.assertTrue(self.client.login(username="90 123 45 67", password=PASSWORD))
        for name in ("accounts_user", "ads_ad", "ads_category", "ads_report"):
            for page in ("changelist", "add"):
                self.assertEqual(self.client.get(reverse(f"admin:{name}_{page}")).status_code, 200, (name, page))
        self.assertEqual(self.client.get(reverse("admin:accounts_user_change", args=[admin.id])).status_code, 200)
        self.client.post(reverse("admin:accounts_user_add"), {
            "phone": "+998907654321", "name": "Yangi", "usable_password": "true",
            "password1": PASSWORD, "password2": PASSWORD,
        })
        self.assertTrue(User.objects.get(phone="+998907654321").check_password(PASSWORD))


class PhoneTests(TestCase):
    def test_clean_phone(self):
        for raw in ("90 123-45-67", "998901234567", "+998 (90) 123 45 67"):
            self.assertEqual(clean_phone(raw), PHONE)
