from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, OperationalError, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from .models import UserProfile

User = get_user_model()


class AuthenticationApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    @patch(
        "accounts.views.RegisterSerializer.is_valid",
        side_effect=OperationalError("no such table: accounts_user"),
    )
    def test_registration_logs_database_errors_and_returns_service_unavailable(
        self, mock_is_valid
    ):
        with self.assertLogs("accounts.views", level="ERROR") as logged:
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
        self.assertEqual(
            response.data["detail"],
            "Registration is temporarily unavailable. Please try again later.",
        )
        self.assertIn("no such table: accounts_user", "\n".join(logged.output))
        mock_is_valid.assert_called_once_with(raise_exception=True)

    @patch(
        "accounts.views.RegisterSerializer.save",
        side_effect=IntegrityError("UNIQUE constraint failed: accounts_user.username"),
    )
    def test_registration_reports_database_constraint_conflicts(self, mock_save):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "alex",
                "email": "alex@example.com",
                "password": "A-safe-password-9842!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data["detail"],
            "Account data conflicts with a database constraint.",
        )
        mock_save.assert_called_once()

    def test_registration_creates_active_user_and_returns_tokens_immediately(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "alex",
                "email": "Alex@example.com",
                "password": "A-safe-password-9842!",
                "first_name": "Alex",
                "last_name": "Reed",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["username"], "alex")
        self.assertEqual(response.data["user"]["email"], "alex@example.com")
        self.assertEqual(response.data["profile"]["currency"], "INR")
        self.assertIsNone(response.data["profile"]["monthly_income"])

        user = User.objects.get(username="alex")
        self.assertTrue(user.is_active)
        self.assertTrue(user.password.startswith("argon2$"))
        self.assertTrue(user.check_password("A-safe-password-9842!"))
        self.assertTrue(UserProfile.objects.filter(user=user).exists())

        # Both username and email (case-insensitive) work for login
        login_username = self.client.post(
            "/api/auth/login/",
            {"username": "alex", "password": "A-safe-password-9842!"},
            format="json",
        )
        self.assertEqual(login_username.status_code, 200)

        login_email = self.client.post(
            "/api/auth/login/",
            {"username": "ALEX@EXAMPLE.COM", "password": "A-safe-password-9842!"},
            format="json",
        )
        self.assertEqual(login_email.status_code, 200)
        self.assertIn("access", login_email.data)

    def test_registration_rejects_duplicate_email_and_username_case_insensitively(self):
        User.objects.create_user(
            username="existing",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )

        dup_email = self.client.post(
            "/api/auth/register/",
            {
                "username": "another",
                "email": "Alex@Example.com",
                "password": "A-safe-password-9842!",
            },
            format="json",
        )
        self.assertEqual(dup_email.status_code, 400)
        self.assertIn("email", dup_email.data)

        dup_username = self.client.post(
            "/api/auth/register/",
            {
                "username": "EXISTING",
                "email": "other@example.com",
                "password": "A-safe-password-9842!",
            },
            format="json",
        )
        self.assertEqual(dup_username.status_code, 400)
        self.assertIn("username", dup_username.data)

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

    def test_otp_and_password_reset_endpoints_are_removed(self):
        for path in (
            "/api/auth/verify-email/",
            "/api/auth/resend-verification/",
            "/api/auth/password-reset/",
            "/api/auth/password-reset/confirm/",
        ):
            self.assertEqual(self.client.post(path, {}, format="json").status_code, 404)

    def test_health_check_verifies_database_and_user_table(self):
        ok_res = self.client.get("/api/health/")
        self.assertEqual(ok_res.status_code, 200)
        self.assertEqual(ok_res.data["status"], "ok")
        self.assertTrue(ok_res.data["accounts_user_table"])
        self.assertTrue(ok_res.data["migrations_applied"])

        with patch(
            "accounts.views.connection.introspection.table_names",
            return_value=["django_migrations"],
        ):
            missing_res = self.client.get("/api/health/")
        self.assertEqual(missing_res.status_code, 503)
        self.assertFalse(missing_res.data["accounts_user_table"])

        with patch(
            "accounts.views.MigrationExecutor.migration_plan",
            return_value=[("accounts", "fake_pending")],
        ):
            pending_res = self.client.get("/api/health/")
        self.assertEqual(pending_res.status_code, 503)
        self.assertFalse(pending_res.data["migrations_applied"])

    def test_login_locks_out_after_repeated_failures_without_otp(self):
        User.objects.create_user(
            username="alex",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )
        for _ in range(5):
            fail_res = self.client.post(
                "/api/auth/login/",
                {"username": "alex", "password": "wrong-password-123"},
                format="json",
            )
            self.assertEqual(fail_res.status_code, 401)

        locked_res = self.client.post(
            "/api/auth/login/",
            {"username": "alex", "password": "A-safe-password-9842!"},
            format="json",
        )
        self.assertEqual(locked_res.status_code, 429)
