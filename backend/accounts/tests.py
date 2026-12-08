import re
from datetime import timedelta

from django.core import mail
from django.core.cache import cache
from django.core.mail.backends.base import BaseEmailBackend
from django.db import IntegrityError, transaction
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .models import EmailVerification, UserProfile

User = get_user_model()


class FailingEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        raise OSError("Test email transport failure.")


class AuthenticationApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def get_verification_code(self):
        match = re.search(
            r"verification code is (\d{6})",
            mail.outbox[-1].body,
        )
        self.assertIsNotNone(match)
        return match.group(1)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_registration_requires_email_verification_before_login(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "alex",
                "email": "Alex@example.com",
                "password": "A-safe-password-9842!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username="alex")
        self.assertTrue(user.check_password("A-safe-password-9842!"))
        self.assertEqual(user.email, "alex@example.com")
        self.assertFalse(user.is_active)
        self.assertTrue(UserProfile.objects.filter(user=user).exists())
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh", response.data)
        self.assertEqual(len(mail.outbox), 1)

        blocked_login = self.client.post(
            "/api/auth/login/",
            {"username": "alex", "password": "A-safe-password-9842!"},
            format="json",
        )
        self.assertEqual(blocked_login.status_code, 401)

        verify = self.client.post(
            "/api/auth/verify-email/",
            {"email": "ALEX@example.com", "code": self.get_verification_code()},
            format="json",
        )
        self.assertEqual(verify.status_code, 200)
        self.assertIn("access", verify.data)
        self.assertIn("refresh", verify.data)
        user.refresh_from_db()
        self.assertTrue(user.is_active)

        login = self.client.post(
            "/api/auth/login/",
            {"username": "alex", "password": "A-safe-password-9842!"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_resend_replaces_verification_code_and_old_code_fails(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "alex",
                "email": "alex@example.com",
                "password": "A-safe-password-9842!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        old_code = self.get_verification_code()
        user = User.objects.get(username="alex")

        cooldown_response = self.client.post(
            "/api/auth/resend-verification/",
            {"email": "alex@example.com"},
            format="json",
        )
        self.assertEqual(cooldown_response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

        EmailVerification.objects.filter(user=user).update(
            sent_at=timezone.now() - timedelta(minutes=2),
        )
        resend_response = self.client.post(
            "/api/auth/resend-verification/",
            {"email": "alex@example.com"},
            format="json",
        )
        self.assertEqual(resend_response.status_code, 200)
        self.assertEqual(len(mail.outbox), 2)

        old_code_response = self.client.post(
            "/api/auth/verify-email/",
            {"email": "alex@example.com", "code": old_code},
            format="json",
        )
        self.assertEqual(old_code_response.status_code, 400)
        verification = EmailVerification.objects.get(user=user)
        self.assertEqual(verification.attempts, 1)

        verify_response = self.client.post(
            "/api/auth/verify-email/",
            {"email": "alex@example.com", "code": self.get_verification_code()},
            format="json",
        )
        self.assertEqual(verify_response.status_code, 200)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_verification_code_expires_and_is_limited_to_five_attempts(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "alex",
                "email": "alex@example.com",
                "password": "A-safe-password-9842!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        code = self.get_verification_code()
        user = User.objects.get(username="alex")
        verification = EmailVerification.objects.get(user=user)

        wrong_code = f"{(int(code) + 1) % 1_000_000:06d}"
        for _ in range(5):
            blocked = self.client.post(
                "/api/auth/verify-email/",
                {"email": "alex@example.com", "code": wrong_code},
                format="json",
            )
            self.assertEqual(blocked.status_code, 400)

        blocked = self.client.post(
            "/api/auth/verify-email/",
            {"email": "alex@example.com", "code": code},
            format="json",
        )
        self.assertEqual(blocked.status_code, 400)
        user.refresh_from_db()
        self.assertFalse(user.is_active)

        EmailVerification.objects.filter(pk=verification.pk).update(
            attempts=0,
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        expired = self.client.post(
            "/api/auth/verify-email/",
            {"email": "alex@example.com", "code": code},
            format="json",
        )
        self.assertEqual(expired.status_code, 400)
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    def test_failed_email_delivery_keeps_account_resendable(self):
        with override_settings(EMAIL_BACKEND="accounts.tests.FailingEmailBackend"):
            response = self.client.post(
                "/api/auth/register/",
                {
                    "username": "alex",
                    "email": "alex@example.com",
                    "password": "A-safe-password-9842!",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 503)
        user = User.objects.get(username="alex")
        self.assertFalse(user.is_active)
        verification = EmailVerification.objects.get(user=user)
        self.assertIsNone(verification.sent_at)

        with override_settings(
            EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        ):
            resend = self.client.post(
                "/api/auth/resend-verification/",
                {"email": "alex@example.com"},
                format="json",
            )

        self.assertEqual(resend.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIsNotNone(
            EmailVerification.objects.get(user=user).sent_at,
        )

    def test_registration_rejects_duplicate_email_case_insensitively(self):
        User.objects.create_user(
            username="existing",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )

        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "another",
                "email": "Alex@Example.com",
                "password": "A-safe-password-9842!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.data)

    def test_registration_rejects_password_similar_to_user_details(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "alex",
                "email": "alex@example.com",
                "password": "alex@example.com123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)

    def test_database_enforces_case_insensitive_email_uniqueness(self):
        User.objects.create_user(
            username="existing",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(
                username="another",
                email="Alex@Example.com",
                password="A-safe-password-9842!",
            )

    def test_profile_requires_authentication_and_is_user_scoped(self):
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

        other_user = User.objects.create_user(
            username="other",
            email="other@example.com",
            password="A-safe-password-9842!",
        )
        other_profile = UserProfile.objects.create(
            user=other_user,
            monthly_income="1000.00",
        )
        user = User.objects.create_user(
            username="alex",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )
        self.client.force_authenticate(user=user)
        response = self.client.patch(
            "/api/auth/me/",
            {"monthly_income": "52000.00"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["profile"]["monthly_income"],
            "52000.00",
        )
        other_profile.refresh_from_db()
        self.assertEqual(str(other_profile.monthly_income), "1000.00")

    def test_profile_rejects_negative_income_and_unsupported_currency(self):
        user = User.objects.create_user(
            username="alex",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )
        self.client.force_authenticate(user=user)

        response = self.client.patch(
            "/api/auth/me/",
            {"monthly_income": "-1", "currency": "USD"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("monthly_income", response.data)
        self.assertIn("currency", response.data)

    def test_login_and_logout_blacklist_refresh_token(self):
        User.objects.create_user(
            username="alex",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )
        login = self.client.post(
            "/api/auth/login/",
            {"username": "alex", "password": "A-safe-password-9842!"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {login.data['access']}"
        )
        logout = self.client.post(
            "/api/auth/logout/",
            {"refresh": login.data["refresh"]},
            format="json",
        )

        self.assertEqual(logout.status_code, 204)
        refresh = self.client.post(
            "/api/auth/token/refresh/",
            {"refresh": login.data["refresh"]},
            format="json",
        )
        self.assertEqual(refresh.status_code, 401)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        FRONTEND_URL="http://localhost:5173",
    )
    def test_password_reset_flow_updates_password_and_invalidates_token(self):
        User.objects.create_user(
            username="alex",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )
        login_before = self.client.post(
            "/api/auth/login/",
            {"username": "alex", "password": "A-safe-password-9842!"},
            format="json",
        )
        self.assertEqual(login_before.status_code, 200)

        unknown_response = self.client.post(
            "/api/auth/password-reset/",
            {"email": "missing@example.com"},
            format="json",
        )
        self.assertEqual(unknown_response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

        reset_response = self.client.post(
            "/api/auth/password-reset/",
            {"email": "Alex@Example.com"},
            format="json",
        )
        self.assertEqual(reset_response.status_code, 200)
        self.assertEqual(reset_response.data, unknown_response.data)
        self.assertEqual(len(mail.outbox), 1)

        match = re.search(r"/reset-password/([^/\s]+)/([^/\s]+)", mail.outbox[0].body)
        self.assertIsNotNone(match)
        uid, token = match.groups()

        weak_confirm = self.client.post(
            "/api/auth/password-reset/confirm/",
            {"uid": uid, "token": token, "new_password": "alex"},
            format="json",
        )
        self.assertEqual(weak_confirm.status_code, 400)
        self.assertIn("new_password", weak_confirm.data)

        confirm = self.client.post(
            "/api/auth/password-reset/confirm/",
            {
                "uid": uid,
                "token": token,
                "new_password": "Brand-New-Password-7410!",
            },
            format="json",
        )
        self.assertEqual(confirm.status_code, 200)

        reused = self.client.post(
            "/api/auth/password-reset/confirm/",
            {
                "uid": uid,
                "token": token,
                "new_password": "Another-New-Password-1234!",
            },
            format="json",
        )
        self.assertEqual(reused.status_code, 400)

        refresh_old = self.client.post(
            "/api/auth/token/refresh/",
            {"refresh": login_before.data["refresh"]},
            format="json",
        )
        self.assertEqual(refresh_old.status_code, 401)

        login_after = self.client.post(
            "/api/auth/login/",
            {"username": "alex", "password": "Brand-New-Password-7410!"},
            format="json",
        )
        self.assertEqual(login_after.status_code, 200)

    @override_settings(EMAIL_BACKEND="accounts.tests.FailingEmailBackend")
    def test_password_reset_reports_email_delivery_failure(self):
        User.objects.create_user(
            username="alex",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )

        response = self.client.post(
            "/api/auth/password-reset/",
            {"email": "alex@example.com"},
            format="json",
        )

        self.assertEqual(response.status_code, 503)
        self.assertIn("email service could not send", response.data["detail"])

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_login_accepts_email_and_reregister_reuses_unverified_account(self):
        first = self.client.post(
            "/api/auth/register/",
            {
                "username": "alex",
                "email": "alex@example.com",
                "password": "A-safe-password-9842!",
            },
            format="json",
        )
        self.assertEqual(first.status_code, 201)

        # Re-registering with the same unverified email succeeds cleanly
        retry = self.client.post(
            "/api/auth/register/",
            {
                "username": "alex2",
                "email": "Alex@example.com",
                "password": "Another-Safe-Password-9842!",
            },
            format="json",
        )
        self.assertEqual(retry.status_code, 201)

        # Verify email and sign in using email (case-insensitive)
        code = self.get_verification_code()
        verify = self.client.post(
            "/api/auth/verify-email/",
            {"email": "alex@example.com", "code": code},
            format="json",
        )
        self.assertEqual(verify.status_code, 200)

        email_login = self.client.post(
            "/api/auth/login/",
            {"username": "ALEX@EXAMPLE.COM", "password": "Another-Safe-Password-9842!"},
            format="json",
        )
        self.assertEqual(email_login.status_code, 200)
        self.assertIn("access", email_login.data)
