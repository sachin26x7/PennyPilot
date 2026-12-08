from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from expenses.models import Expense
from .models import CategoryBudget, MonthlyBudget
from .serializers import MonthlyBudgetSerializer
from .services import budget_summary


class BudgetModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="alex",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )

    def test_monthly_budget_is_unique_per_user_and_month(self):
        MonthlyBudget.objects.create(
            user=self.user, year=2026, month=9, amount=Decimal("1000.00")
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            MonthlyBudget.objects.create(
                user=self.user, year=2026, month=9, amount=Decimal("1200.00")
            )

    def test_category_budget_is_unique_within_monthly_budget(self):
        budget = MonthlyBudget.objects.create(
            user=self.user, year=2026, month=9, amount=Decimal("1000.00")
        )
        CategoryBudget.objects.create(
            monthly_budget=budget, category="food", amount=Decimal("300.00")
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            CategoryBudget.objects.create(
                monthly_budget=budget, category="food", amount=Decimal("400.00")
            )

    def test_monthly_budget_serializer_rejects_invalid_period_and_amount(self):
        serializer = MonthlyBudgetSerializer(
            data={"year": 2026, "month": 13, "amount": "0.00"}
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("month", serializer.errors)
        self.assertIn("amount", serializer.errors)

    def test_alert_threshold_uses_exact_amounts_before_rounding_percent(self):
        summary = budget_summary(Decimal("40000.00"), Decimal("31998.00"))

        self.assertEqual(summary["utilization_percent"], "80.00")
        self.assertEqual(summary["alert"], "on_track")


class BudgetApiTests(TestCase):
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

    def add_expense(self, user, amount, category="food", expense_date="2026-09-10"):
        return Expense.objects.create(
            user=user,
            title="Expense",
            amount=amount,
            category=category,
            expense_date=expense_date,
            payment_method="upi",
        )

    def test_budget_api_requires_authentication(self):
        response = self.client.get("/api/budgets/")

        self.assertEqual(response.status_code, 401)

    def test_monthly_budget_crud_and_summary_uses_owned_month_expenses(self):
        self.add_expense(self.user, "500.00", "food")
        self.add_expense(self.user, "300.00", "transportation")
        self.add_expense(self.other_user, "900.00", "food")
        self.add_expense(
            self.user,
            "400.00",
            "food",
            expense_date="2026-08-10",
        )
        self.client.force_authenticate(user=self.user)

        created = self.client.post(
            "/api/budgets/",
            {"year": 2026, "month": 9, "amount": "1000.00"},
            format="json",
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["summary"]["spent"], "800.00")
        self.assertEqual(created.data["summary"]["remaining"], "200.00")
        self.assertEqual(created.data["summary"]["utilization_percent"], "80.00")
        self.assertEqual(created.data["summary"]["alert"], "warning")

        budget_id = created.data["id"]
        updated = self.client.patch(
            f"/api/budgets/{budget_id}/",
            {"amount": "2000.00"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["summary"]["alert"], "on_track")

        listed = self.client.get("/api/budgets/")
        self.assertEqual(listed.data["count"], 1)

        deleted = self.client.delete(f"/api/budgets/{budget_id}/")
        self.assertEqual(deleted.status_code, 204)

    def test_monthly_budget_validation_and_owner_isolation(self):
        budget = MonthlyBudget.objects.create(
            user=self.other_user,
            year=2026,
            month=9,
            amount="1000.00",
        )
        self.client.force_authenticate(user=self.user)

        self.assertEqual(
            self.client.get(f"/api/budgets/{budget.pk}/").status_code,
            404,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/budgets/{budget.pk}/",
                {"amount": "1.00"},
                format="json",
            ).status_code,
            404,
        )

        invalid = self.client.post(
            "/api/budgets/",
            {"year": 2026, "month": 13, "amount": "0.00"},
            format="json",
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("month", invalid.data)
        self.assertIn("amount", invalid.data)

    def test_category_budget_crud_validation_and_summary(self):
        self.add_expense(self.user, "500.00", "food")
        self.client.force_authenticate(user=self.user)
        monthly_budget = MonthlyBudget.objects.create(
            user=self.user,
            year=2026,
            month=9,
            amount="1000.00",
        )
        url = f"/api/budgets/{monthly_budget.pk}/categories/"

        created = self.client.post(
            url,
            {"category": "food", "amount": "600.00"},
            format="json",
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["summary"]["spent"], "500.00")
        self.assertEqual(created.data["summary"]["utilization_percent"], "83.33")
        self.assertEqual(created.data["summary"]["alert"], "warning")

        duplicate = self.client.post(
            url,
            {"category": "food", "amount": "700.00"},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)

        category_budget_id = created.data["id"]
        updated = self.client.patch(
            f"{url}{category_budget_id}/",
            {"amount": "400.00"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["summary"]["alert"], "exceeded")

        deleted = self.client.delete(f"{url}{category_budget_id}/")
        self.assertEqual(deleted.status_code, 204)

    def test_category_budget_cannot_be_accessed_through_another_users_budget(self):
        other_budget = MonthlyBudget.objects.create(
            user=self.other_user,
            year=2026,
            month=9,
            amount="1000.00",
        )
        category_budget = CategoryBudget.objects.create(
            monthly_budget=other_budget,
            category="food",
            amount="500.00",
        )
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            f"/api/budgets/{other_budget.pk}/categories/{category_budget.pk}/"
        )

        self.assertEqual(response.status_code, 404)

    def test_alert_boundaries_at_80_and_100_percent(self):
        self.client.force_authenticate(user=self.user)
        summaries = []
        for month, spent in ((1, "79.99"), (2, "80.00"), (3, "100.00")):
            MonthlyBudget.objects.create(
                user=self.user,
                year=2026,
                month=month,
                amount="100.00",
            )
            self.add_expense(
                self.user,
                spent,
                expense_date=f"2026-{month:02d}-10",
            )

        response = self.client.get("/api/budgets/")
        for result in response.data["results"]:
            summaries.append((result["month"], result["summary"]["alert"]))

        self.assertEqual(
            summaries,
            [(3, "exceeded"), (2, "warning"), (1, "on_track")],
        )

    def test_budgets_filter_by_year_and_month_and_alerts_endpoint(self):
        b1 = MonthlyBudget.objects.create(
            user=self.user, year=2026, month=8, amount=Decimal("1000.00")
        )
        b2 = MonthlyBudget.objects.create(
            user=self.user, year=2026, month=9, amount=Decimal("1000.00")
        )
        CategoryBudget.objects.create(
            monthly_budget=b2, category="food", amount=Decimal("200.00")
        )
        CategoryBudget.objects.create(
            monthly_budget=b2, category="travel", amount=Decimal("300.00")
        )
        self.add_expense(self.user, "220.00", category="food", expense_date="2026-09-10")
        self.add_expense(self.user, "600.00", category="travel", expense_date="2026-09-12")
        # Total spent in 2026-09 = 820.00 (82% warning); food = 220 (exceeded); travel = 600 (exceeded)
        self.client.force_authenticate(user=self.user)

        filtered = self.client.get("/api/budgets/?year=2026&month=9")
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.data["count"], 1)
        self.assertEqual(filtered.data["results"][0]["id"], b2.pk)
        self.assertNotEqual(filtered.data["results"][0]["id"], b1.pk)

        invalid = self.client.get("/api/budgets/?year=2026&month=13")
        self.assertEqual(invalid.status_code, 400)

        alerts = self.client.get("/api/budgets/alerts/?year=2026&month=9")
        self.assertEqual(alerts.status_code, 200)
        self.assertEqual(alerts.data["total_alerts"], 3)
        self.assertEqual(alerts.data["warning_count"], 1)
        self.assertEqual(alerts.data["exceeded_count"], 2)

    def test_savings_goal_crud_and_user_isolation(self):
        self.assertEqual(self.client.get("/api/goals/").status_code, 401)
        self.client.force_authenticate(user=self.user)

        created = self.client.post(
            "/api/goals/",
            {
                "title": "Emergency fund",
                "target_amount": "100000.00",
                "current_saved": "25000.00",
                "goal_type": "long_term",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["progress_percent"], "25.00")
        self.assertEqual(created.data["remaining_amount"], "75000.00")
        goal_id = created.data["id"]

        self.client.force_authenticate(user=self.other_user)
        self.assertEqual(self.client.get(f"/api/goals/{goal_id}/").status_code, 404)
