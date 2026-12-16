import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from backend.models import EmailVerificationCode

User = get_user_model()

class EmailVerificationTests(TestCase):
    """Confirmation de l'e-mail par code avant la première connexion d'un client."""

    PASSWORD = "MotDePasse!2026"

    def signup(self):
        return self.client.post(reverse("signup"), {
            "username": "kossi", "first_name": "Kossi", "last_name": "A",
            "email": "kossi@exemple.tg", "phone": "",
            "password1": self.PASSWORD, "password2": self.PASSWORD,
        })

    def last_code(self):
        return re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)

    def wrong_code(self):
        return "000000" if self.last_code() != "000000" else "111111"

    def test_signup_sends_code_and_does_not_log_in(self):
        r = self.signup()
        self.assertRedirects(r, reverse("verify_email"))
        user = User.objects.get(username="kossi")
        self.assertFalse(user.email_verified)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["kossi@exemple.tg"])
        self.assertRedirects(self.client.get(reverse("tickets:dashboard")),
                             reverse("login") + "?next=/")
        self.assertNotIn(self.last_code(), user.verification_code.code_hash)

    def test_correct_code_verifies_and_logs_in(self):
        self.signup()
        r = self.client.post(reverse("verify_email"), {"code": self.last_code()})
        self.assertRedirects(r, reverse("tickets:dashboard"))
        user = User.objects.get(username="kossi")
        self.assertTrue(user.email_verified)
        self.assertFalse(EmailVerificationCode.objects.filter(user=user).exists())

    def test_wrong_code_and_attempt_limit(self):
        self.signup()
        good, bad = self.last_code(), self.wrong_code()
        r = self.client.post(reverse("verify_email"), {"code": bad})
        self.assertContains(r, "Code incorrect. Il vous reste 4 essai(s).")
        for _ in range(4):
            r = self.client.post(reverse("verify_email"), {"code": bad})
        self.assertContains(r, "Trop d&#x27;essais incorrects")
        r = self.client.post(reverse("verify_email"), {"code": good})
        self.assertContains(r, "Trop d&#x27;essais incorrects")
        self.assertFalse(User.objects.get(username="kossi").email_verified)

    def test_expired_code_is_refused(self):
        self.signup()
        code = self.last_code()
        EmailVerificationCode.objects.update(created_at=timezone.now() - timedelta(minutes=16))
        r = self.client.post(reverse("verify_email"), {"code": code})
        self.assertContains(r, "Ce code a expiré")

    def test_resend_respects_delay(self):
        self.signup()
        self.client.post(reverse("verify_email"), {"resend": "1"}, follow=True)
        self.assertEqual(len(mail.outbox), 1)
        EmailVerificationCode.objects.update(created_at=timezone.now() - timedelta(minutes=2))
        old = self.last_code()
        self.client.post(reverse("verify_email"), {"resend": "1"})
        self.assertEqual(len(mail.outbox), 2)
        if old != self.last_code():
            r = self.client.post(reverse("verify_email"), {"code": old})
            self.assertContains(r, "Code incorrect")

    def test_unverified_client_cannot_log_in(self):
        self.signup()
        self.client.logout()
        EmailVerificationCode.objects.update(created_at=timezone.now() - timedelta(minutes=2))
        r = self.client.post(reverse("login"), {"username": "kossi", "password": self.PASSWORD})
        self.assertRedirects(r, reverse("verify_email"))
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(len(mail.outbox), 2)
        r = self.client.post(reverse("verify_email"), {"code": self.last_code()})
        self.assertRedirects(r, reverse("tickets:dashboard"))
        self.client.logout()
        r = self.client.post(reverse("login"), {"username": "kossi", "password": self.PASSWORD})
        self.assertRedirects(r, reverse("tickets:dashboard"))

    def test_verification_page_without_pending_signup(self):
        self.assertRedirects(self.client.get(reverse("verify_email")), reverse("login"))

    def test_staff_accounts_are_not_affected(self):
        User.objects.create_user("agent", email="a@exemple.tg", password=self.PASSWORD, role="AGENT")
        r = self.client.post(reverse("login"), {"username": "agent", "password": self.PASSWORD})
        self.assertRedirects(r, reverse("tickets:dashboard"))
        self.assertEqual(len(mail.outbox), 0)