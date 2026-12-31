from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings

from . import delivery

SMS_SETTINGS = dict(ESKIZ_EMAIL="a@b.uz", ESKIZ_PASSWORD="parol", ESKIZ_FROM="4546", EMAIL_HOST="")
MAIL_SETTINGS = dict(EMAIL_HOST="smtp.example.com", DEFAULT_FROM_EMAIL="noreply@abibozor.uz")


class DeliveryTests(TestCase):
    def setUp(self):
        cache.clear()

    @override_settings(**MAIL_SETTINGS)
    def test_email_code_goes_as_mail(self):
        delivery.send("Ali@Example.com", "123456")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["Ali@Example.com"])
        self.assertIn("123456", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].from_email, "noreply@abibozor.uz")

    @override_settings(**SMS_SETTINGS)
    def test_sms_logs_in_then_sends_with_token(self):
        calls = []

        def fake(path, data, token=None):
            calls.append((path, data, token))
            return {"data": {"token": "T1"}} if path == "/auth/login" else {"status": "waiting"}

        with patch.object(delivery, "eskiz", side_effect=fake):
            delivery.send("+998901234567", "654321")
        self.assertEqual(calls[0], ("/auth/login", {"email": "a@b.uz", "password": "parol"}, None))
        path, data, token = calls[1]
        self.assertEqual((path, token), ("/message/sms/send", "T1"))
        self.assertEqual(data["mobile_phone"], "998901234567")
        self.assertEqual(data["from"], "4546")
        self.assertIn("654321", data["message"])

    @override_settings(**SMS_SETTINGS)
    def test_sms_provider_error_becomes_delivery_error(self):
        with patch.object(delivery, "eskiz", side_effect=OSError("tarmoq yo'q")):
            with self.assertRaises(delivery.DeliveryError):
                delivery.send("+998901234567", "654321")

    @override_settings(DEBUG=False, EMAIL_HOST="", ESKIZ_EMAIL="")
    def test_nothing_configured_outside_debug_refuses(self):
        with self.assertRaises(delivery.DeliveryError):
            delivery.send("+998901234567", "654321")

    @override_settings(DEBUG=True, EMAIL_HOST="", ESKIZ_EMAIL="")
    def test_debug_prints_code_locally(self):
        with patch("builtins.print") as printed:
            delivery.send("+998901234567", "654321")
        self.assertIn("654321", str(printed.call_args))
