from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from django.test import Client, TestCase, override_settings

from .models import User

GOOGLE = dict(
    GOOGLE_CLIENT_ID="id-123", GOOGLE_CLIENT_SECRET="sir", GOOGLE_REDIRECT_URI="https://sayt.uz/api/auth/google/callback/",
)


def profile(**extra):
    return {"email": "Ali@Gmail.com", "email_verified": True, "name": "Ali Valiyev", **extra}


@override_settings(**GOOGLE)
class GoogleTests(TestCase):
    def start(self, client, next_="/elon-berish"):
        r = client.get("/api/auth/google/start/", {"next": next_})
        self.assertEqual(r.status_code, 302)
        q = parse_qs(urlparse(r["Location"]).query)
        self.assertEqual(q["client_id"], ["id-123"])
        self.assertEqual(q["redirect_uri"], [GOOGLE["GOOGLE_REDIRECT_URI"]])
        return q["state"][0]

    def callback(self, client, state, code="kod", **extra):
        return client.get("/api/auth/google/callback/", {"state": state, "code": code, **extra})

    def test_providers_follow_settings(self):
        self.assertEqual(self.client.get("/api/auth/providers/").json(), {"google": True})
        with override_settings(GOOGLE_CLIENT_SECRET=""):
            self.assertEqual(self.client.get("/api/auth/providers/").json(), {"google": False})
            self.assertEqual(self.client.get("/api/auth/google/start/").status_code, 400)

    def test_new_google_user_is_created_and_logged_in(self):
        c = Client()
        state = self.start(c)
        with patch("accounts.google.fetch_profile", return_value={"email": "ali@gmail.com", "name": "Ali Valiyev"}):
            r = self.callback(c, state)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/elon-berish")
        user = User.objects.get()
        self.assertEqual((user.email, user.phone, user.email_verified, user.has_usable_password()), ("ali@gmail.com", None, True, False))
        self.assertEqual(c.get("/api/auth/me/").json()["user"]["email"], "ali@gmail.com")

    def test_existing_email_account_is_linked_not_duplicated(self):
        User.objects.create_user(None, "Bozor-2026", email="ali@gmail.com", name="Ali", email_verified=True)
        c = Client()
        state = self.start(c)
        with patch("accounts.google.fetch_profile", return_value={"email": "ali@gmail.com", "name": "Ali"}):
            self.callback(c, state)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(c.get("/api/auth/me/").json()["user"]["id"], User.objects.get().id)

    def test_wrong_state_is_refused(self):
        c = Client()
        self.start(c)
        with patch("accounts.google.fetch_profile") as fetch:
            r = self.callback(c, "boshqa")
        fetch.assert_not_called()
        self.assertEqual(r["Location"], "/kirish?xato=bad_state")
        self.assertFalse(User.objects.exists())

    def test_state_is_single_use(self):
        c = Client()
        state = self.start(c)
        with patch("accounts.google.fetch_profile", return_value={"email": "a@b.uz", "name": "A"}):
            self.callback(c, state)
            r = self.callback(c, state)
        self.assertEqual(r["Location"], "/kirish?xato=bad_state")

    def test_unverified_google_email_is_refused(self):
        from .google import GoogleError
        c = Client()
        state = self.start(c)
        with patch("accounts.google.fetch_profile", side_effect=GoogleError("email tasdiqlanmagan")):
            r = self.callback(c, state)
        self.assertEqual(r["Location"], "/kirish?xato=google_failed")
        self.assertFalse(User.objects.exists())

    def test_user_cancel_and_blocked_account(self):
        c = Client()
        state = self.start(c)
        self.assertEqual(self.callback(c, state, code="", error="access_denied")["Location"], "/kirish?xato=cancelled")
        User.objects.create_user(None, "Bozor-2026", email="ali@gmail.com", is_active=False, email_verified=True)
        state = self.start(c)
        with patch("accounts.google.fetch_profile", return_value={"email": "ali@gmail.com", "name": "Ali"}):
            r = self.callback(c, state)
        self.assertEqual(r["Location"], "/kirish?xato=blocked")
        self.assertIsNone(Client().get("/api/auth/me/").json()["user"])

    def test_unverified_email_account_is_not_taken_over(self):
        owner = User.objects.create_user(None, "Bozor-2026", email="ali@gmail.com", name="Ali")
        User.objects.filter(pk=owner.pk).update(email_verified=False)
        c = Client()
        state = self.start(c)
        with patch("accounts.google.fetch_profile", return_value={"email": "ali@gmail.com", "name": "Ali"}):
            r = self.callback(c, state)
        self.assertEqual(r["Location"], "/kirish?xato=unverified_email")
        self.assertIsNone(Client().get("/api/auth/me/").json()["user"])
        owner.refresh_from_db()
        self.assertTrue(owner.check_password("Bozor-2026"))

    def test_outside_redirect_is_not_followed(self):
        c = Client()
        state = self.start(c, next_="https://evil.uz")
        with patch("accounts.google.fetch_profile", return_value={"email": "ali@gmail.com", "name": "Ali"}):
            r = self.callback(c, state)
        self.assertEqual(r["Location"], "/kabinet")

    def test_token_exchange_sends_secret_and_reads_profile(self):
        from . import google
        answers = [{"access_token": "AT"}, {"email": "ali@gmail.com", "email_verified": True, "name": "Ali"}]
        with patch.object(google, "_post_json", side_effect=lambda *a, **k: answers.pop(0)) as post:
            got = google.fetch_profile("kod")
        self.assertEqual(got, {"email": "ali@gmail.com", "name": "Ali"})
        self.assertEqual(post.call_args_list[0].args[1]["client_secret"], "sir")
        self.assertEqual(post.call_args_list[1].kwargs["headers"], {"Authorization": "Bearer AT"})
