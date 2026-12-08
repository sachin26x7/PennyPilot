from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import UserProfile
from budgets.models import MonthlyBudget, SavingsGoal
from expenses.models import Expense


class ReportsAndHealthApiTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="alex",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )
        self.other_user = user_model.objects.create_user(
            username="sam",
            email="sam@example.com",
            password="A-safe-password-9842!",
        )
        self.client = APIClient()

    def _add_expense(self, user, title, amount, category, expense_date, merchant=""):
        return Expense.objects.create(
            user=user,
            title=title,
            merchant_name=merchant,
            amount=Decimal(amount),
            category=category,
            expense_date=expense_date,
            payment_method="upi",
        )

    def test_health_score_recurring_detection_and_isolation(self):
        UserProfile.objects.create(user=self.user, monthly_income="50000.00")
        MonthlyBudget.objects.create(
            user=self.user, year=2026, month=9, amount="20000.00"
        )
        SavingsGoal.objects.create(
            user=self.user,
            title="Emergency Fund",
            target_amount="100000.00",
            current_saved="50000.00",
        )

        # Monthly recurring Netflix charges + isolated other user charge
        for month_num in (6, 7, 8, 9):
            self._add_expense(
                self.user,
                "Netflix",
                "649.00",
                "entertainment",
                f"2026-0{month_num}-10",
                merchant="Netflix",
            )
        self._add_expense(
            self.other_user,
            "Other Cloud",
            "2000.00",
            "utilities",
            "2026-09-10",
            merchant="OtherCloud",
        )

        self.client.force_authenticate(user=self.user)

        health_res = self.client.get("/api/reports/health-score/?year=2026&month=9")
        self.assertEqual(health_res.status_code, 200)
        self.assertGreaterEqual(health_res.data["score"], 75)
        self.assertEqual(len(health_res.data["pillars"]), 4)

        rec_res = self.client.get("/api/reports/recurring/?as_of=2026-09-25")
        self.assertEqual(rec_res.status_code, 200)
        self.assertEqual(rec_res.data["recurring_count"], 1)
        self.assertEqual(rec_res.data["items"][0]["name"], "Netflix")
        self.assertEqual(rec_res.data["items"][0]["cadence"], "monthly")
        self.assertEqual(rec_res.data["items"][0]["next_expected_date"], "2026-10-10")

    @override_settings(AI_API_KEY="")
    def test_csv_pdf_exports_and_ai_summary_guard(self):
        self._add_expense(self.user, "=SUM(A1:A2)", "450.00", "food", "2026-09-05")
        self._add_expense(self.other_user, "Secret expense", "9999.00", "travel", "2026-09-06")
        self.client.force_authenticate(user=self.user)

        csv_res = self.client.get("/api/reports/export/csv/?year=2026&month=9")
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("text/csv", csv_res["Content-Type"])
        csv_text = csv_res.content.decode("utf-8")
        self.assertIn("'=SUM(A1:A2)", csv_text)
        self.assertNotIn("Secret expense", csv_text)

        pdf_res = self.client.get("/api/reports/export/pdf/?year=2026&month=9")
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res["Content-Type"], "application/pdf")
        self.assertTrue(pdf_res.content.startswith(b"%PDF-1.4"))
        self.assertTrue(pdf_res.content.strip().endswith(b"%%EOF"))

        ai_res = self.client.post(
            "/api/reports/monthly/ai-summary/",
            {"year": 2026, "month": 9},
            format="json",
        )
        self.assertEqual(ai_res.status_code, 503)
