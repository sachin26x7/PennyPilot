from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import UserProfile
from budgets.models import CategoryBudget, MonthlyBudget, SavingsGoal
from expenses.models import Expense, Income


class DashboardApiTests(TestCase):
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

    def add_expense(self, user, title, amount, category, expense_date):
        return Expense.objects.create(
            user=user,
            title=title,
            amount=amount,
            category=category,
            expense_date=expense_date,
            payment_method="upi",
        )

    def test_dashboard_requires_authentication(self):
        response = self.client.get("/api/analytics/dashboard/")

        self.assertEqual(response.status_code, 401)

    def test_dashboard_returns_only_owned_financial_facts(self):
        UserProfile.objects.create(user=self.user, monthly_income="5000.00")
        budget = MonthlyBudget.objects.create(
            user=self.user, year=2026, month=9, amount="1000.00"
        )
        CategoryBudget.objects.create(
            monthly_budget=budget, category="food", amount="300.00"
        )
        self.add_expense(self.user, "Groceries", "250.00", "food", "2026-09-10")
        self.add_expense(
            self.user, "Bus pass", "150.00", "transportation", "2026-09-20"
        )
        self.add_expense(self.user, "Earlier", "300.00", "food", "2026-08-03")
        self.add_expense(self.other_user, "Other user", "9000.00", "food", "2026-09-10")
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            "/api/analytics/dashboard/?year=2026&month=9"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["monthly_expenses"], "400.00")
        self.assertEqual(response.data["monthly_budget"], "1000.00")
        self.assertEqual(response.data["remaining_budget"], "600.00")
        self.assertEqual(response.data["spending_percent"], "40.00")
        self.assertEqual(response.data["monthly_income"], "5000.00")
        self.assertEqual(response.data["savings_amount"], "4600.00")
        self.assertEqual(response.data["previous_month"]["total"], "300.00")
        self.assertEqual(response.data["previous_month"]["change_amount"], "100.00")
        self.assertEqual(response.data["previous_month"]["change_percent"], "33.33")
        self.assertEqual(response.data["category_spending"][0]["category"], "food")
        self.assertEqual(response.data["category_spending"][0]["budget_amount"], "300.00")
        self.assertEqual(len(response.data["monthly_trend"]), 6)
        self.assertEqual(response.data["recent_transactions"][0]["title"], "Bus pass")

    def test_dashboard_without_optional_income_or_budget_returns_nulls(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            "/api/analytics/dashboard/?year=2026&month=9"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["monthly_expenses"], "0.00")
        self.assertIsNone(response.data["monthly_budget"])
        self.assertIsNone(response.data["remaining_budget"])
        self.assertIsNone(response.data["spending_percent"])
        self.assertIsNone(response.data["monthly_income"])
        self.assertIsNone(response.data["savings_amount"])
        self.assertIsNone(response.data["previous_month"]["change_percent"])
        self.assertEqual(response.data["category_spending"], [])
        self.assertEqual(response.data["recent_transactions"], [])

    def test_dashboard_rejects_invalid_period(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            "/api/analytics/dashboard/?year=2026&month=13"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("month", response.data)

    def test_dashboard_rejects_year_that_cannot_form_next_month_boundary(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            "/api/analytics/dashboard/?year=9999&month=12"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("year", response.data)

    def test_month_shift_handles_year_boundary(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            "/api/analytics/dashboard/?year=2026&month=1"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["previous_month"]["year"], 2025)
        self.assertEqual(response.data["previous_month"]["month"], 12)

    def test_dashboard_prefers_recorded_income_entries_over_profile_fallback(self):
        UserProfile.objects.create(user=self.user, monthly_income="5000.00")
        Income.objects.create(
            user=self.user,
            title="Salary",
            amount="12000.00",
            source="salary",
            income_date="2026-09-01",
        )
        self.add_expense(self.user, "Groceries", "2000.00", "food", "2026-09-10")
        self.client.force_authenticate(user=self.user)

        response = self.client.get("/api/analytics/dashboard/?year=2026&month=9")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["monthly_income"], "12000.00")
        self.assertEqual(response.data["savings_amount"], "10000.00")

    def test_yearly_analytics_and_openapi_schema(self):
        self.add_expense(self.user, "2025 spend", "500.00", "food", "2025-05-10")
        self.add_expense(self.user, "Rent", "1000.00", "housing", "2026-01-05")
        self.add_expense(self.user, "Groceries", "500.00", "food", "2026-03-15")
        self.add_expense(self.other_user, "Other", "9999.00", "food", "2026-03-15")
        Income.objects.create(
            user=self.user,
            title="Bonus",
            amount="4000.00",
            source="freelance",
            income_date="2026-03-01",
        )
        self.client.force_authenticate(user=self.user)

        yearly = self.client.get("/api/analytics/yearly/?year=2026")
        self.assertEqual(yearly.status_code, 200)
        self.assertEqual(yearly.data["total_expenses"], "1500.00")
        self.assertEqual(yearly.data["previous_year_total"], "500.00")
        self.assertEqual(yearly.data["change_amount"], "1000.00")
        self.assertEqual(yearly.data["change_percent"], "200.00")
        self.assertEqual(yearly.data["total_income"], "4000.00")
        self.assertEqual(yearly.data["net_savings"], "2500.00")
        self.assertEqual(yearly.data["active_months"], 2)
        self.assertEqual(yearly.data["average_monthly_spending"], "750.00")
        self.assertEqual(yearly.data["highest_month"]["month"], 1)
        self.assertEqual(yearly.data["lowest_month"]["month"], 3)
        self.assertEqual(len(yearly.data["monthly_comparison"]), 12)
        self.assertEqual(yearly.data["category_totals"][0]["category"], "housing")
        self.assertEqual(yearly.data["payment_methods"][0]["payment_method"], "upi")

        schema_user = self.client.get("/api/schema/")
        self.assertEqual(schema_user.status_code, 403)

        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        schema_staff = self.client.get("/api/schema/")
        self.assertEqual(schema_staff.status_code, 200)

    def test_simulator_rejects_nan_infinity_and_bool_adjustments(self):
        self.client.force_authenticate(user=self.user)
        for bad_payload in (
            {"category_adjustments": {"food": {"reduction_percent": "NaN"}}},
            {"category_adjustments": {"food": {"proposed_budget": "Infinity"}}},
            {"category_adjustments": {"food": {"reduction_percent": True}}},
        ):
            res = self.client.post("/api/analytics/simulate/", bad_payload, format="json")
            self.assertEqual(res.status_code, 400)

    def test_ml_forecast_handles_empty_insufficient_and_multi_month_history(self):
        self.assertEqual(self.client.get("/api/analytics/forecast/").status_code, 401)
        self.client.force_authenticate(user=self.user)

        empty_res = self.client.get("/api/analytics/forecast/?as_of=2026-09-15")
        self.assertEqual(empty_res.status_code, 200)
        self.assertEqual(empty_res.data["data_status"], "empty")
        self.assertIsNone(empty_res.data["next_month_forecast"])

        # Add 2 months only -> insufficient_history, but EOM estimate available
        self.add_expense(self.user, "Aug food", "1000.00", "food", "2026-08-10")
        self.add_expense(self.user, "Sep food", "600.00", "food", "2026-09-10")
        insuff_res = self.client.get("/api/analytics/forecast/?as_of=2026-09-15")
        self.assertEqual(insuff_res.status_code, 200)
        self.assertEqual(insuff_res.data["data_status"], "insufficient_history")
        self.assertEqual(insuff_res.data["history_months"], 2)
        self.assertIsNotNone(insuff_res.data["end_of_month_estimate"])
        self.assertIsNone(insuff_res.data["next_month_forecast"])

        # Add earlier months so >= 3 months exist, with clear upward trend in food & downward in travel
        # Also add other_user huge expense to verify user isolation
        self.add_expense(self.other_user, "Other spend", "500000.00", "food", "2026-06-10")
        self.add_expense(self.user, "May food", "500.00", "food", "2026-05-10")
        self.add_expense(self.user, "Jun food", "700.00", "food", "2026-06-10")
        self.add_expense(self.user, "Jul food", "900.00", "food", "2026-07-10")
        self.add_expense(self.user, "May travel", "800.00", "travel", "2026-05-12")
        self.add_expense(self.user, "Jun travel", "600.00", "travel", "2026-06-12")
        self.add_expense(self.user, "Jul travel", "400.00", "travel", "2026-07-12")
        self.add_expense(self.user, "Aug travel", "200.00", "travel", "2026-08-12")

        ready_res = self.client.get("/api/analytics/forecast/?as_of=2026-09-28")
        self.assertEqual(ready_res.status_code, 200)
        self.assertEqual(ready_res.data["data_status"], "ready")
        forecast = ready_res.data["next_month_forecast"]
        self.assertIsNotNone(forecast)
        self.assertLessEqual(float(forecast["lower_bound"]), float(forecast["expected"]))
        self.assertGreaterEqual(float(forecast["upper_bound"]), float(forecast["expected"]))
        self.assertIn("Food & Dining", ready_res.data["trends"]["increasing"])
        self.assertIn("Travel", ready_res.data["trends"]["decreasing"])
        self.assertTrue(len(ready_res.data["factors"]) >= 3)
        self.assertTrue(ready_res.data["timeline"][-1]["is_forecast"])

    def test_what_if_simulator_and_scenario_comparison(self):
        UserProfile.objects.create(user=self.user, monthly_income="50000.00")
        self.add_expense(self.user, "Dining", "10000.00", "food", "2026-09-10")
        self.add_expense(self.user, "Rent", "20000.00", "housing", "2026-09-05")
        self.client.force_authenticate(user=self.user)

        # Baseline spend = 30000, income = 50000 => baseline monthly savings = 20000.
        # Reduce food by 50% (-5000) => proposed spend = 25000 => proposed monthly savings = 25000.
        # Goal = 100000 => baseline months = 5, proposed months = 4, months_saved = 1.
        sim = self.client.post(
            "/api/analytics/simulate/",
            {
                "year": 2026,
                "month": 9,
                "goal_amount": "100000.00",
                "category_adjustments": {
                    "food": {"reduction_percent": 50},
                },
            },
            format="json",
        )
        self.assertEqual(sim.status_code, 200)
        self.assertEqual(sim.data["summary"]["baseline_total_spending"], "30000.00")
        self.assertEqual(sim.data["summary"]["proposed_total_spending"], "25000.00")
        self.assertEqual(sim.data["summary"]["expense_reduction_savings"], "5000.00")
        self.assertEqual(sim.data["summary"]["baseline_monthly_savings"], "20000.00")
        self.assertEqual(sim.data["summary"]["proposed_monthly_savings"], "25000.00")
        self.assertEqual(sim.data["goal_projection"]["baseline_months_to_goal"], 5)
        self.assertEqual(sim.data["goal_projection"]["proposed_months_to_goal"], 4)
        self.assertEqual(sim.data["goal_projection"]["months_saved"], 1)

        # Save scenario and verify user isolation
        saved = self.client.post(
            "/api/scenarios/",
            {
                "name": "Trim dining 50%",
                "goal_amount": "100000.00",
                "category_adjustments": {"food": {"reduction_percent": 50}},
            },
            format="json",
        )
        self.assertEqual(saved.status_code, 201)
        scenario_id = saved.data["id"]
        self.assertIn("simulation", saved.data)

        self.client.force_authenticate(user=self.other_user)
        self.assertEqual(self.client.get(f"/api/scenarios/{scenario_id}/").status_code, 404)

    def test_anomaly_detection_dismissal_restore_and_user_isolation(self):
        # Other user has massive spikes that must not contaminate alex's baselines
        for m in range(6, 10):
            self.add_expense(self.other_user, "Private yacht", "95000.00", "travel", f"2026-0{m}-10")

        # Insufficient history returns has_sufficient_data=False
        self.add_expense(self.user, "Coffee", "200.00", "food", "2026-09-02")
        self.client.force_authenticate(user=self.user)
        low_res = self.client.get("/api/analytics/anomalies/?year=2026&month=9")
        self.assertEqual(low_res.status_code, 200)
        self.assertFalse(low_res.data["has_sufficient_data"])

        # Add baseline food expenses across June, July, August + normal September + big outlier + duplicate
        for m in (6, 7, 8):
            self.add_expense(self.user, "Groceries", "1000.00", "food", f"2026-0{m}-05")
            self.add_expense(self.user, "Lunch", "500.00", "food", f"2026-0{m}-15")
            self.add_expense(self.user, "Metro", "300.00", "transportation", f"2026-0{m}-20")

        self.add_expense(self.user, "September Groceries", "1050.00", "food", "2026-09-04")
        outlier = self.add_expense(self.user, "Fine Dining Banquet", "8500.00", "food", "2026-09-12")
        self.add_expense(self.user, "StreamPlus", "499.00", "entertainment", "2026-09-18")
        dup = self.add_expense(self.user, "StreamPlus", "499.00", "entertainment", "2026-09-19")

        res = self.client.get("/api/analytics/anomalies/?year=2026&month=9")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["has_sufficient_data"])
        keys = [item["anomaly_key"] for item in res.data["anomalies"]]
        self.assertIn(f"tx:{outlier.id}", keys)
        self.assertIn("cat:food:2026-09", keys)
        self.assertIn(f"dup:{dup.id}", keys)

        # Dismiss the outlier and ensure it stays hidden unless include_dismissed=true
        dismiss = self.client.post(
            "/api/analytics/anomalies/dismiss/",
            {"anomaly_key": f"tx:{outlier.id}", "reason": "Birthday dinner"},
            format="json",
        )
        self.assertEqual(dismiss.status_code, 200)

        after_dismiss = self.client.get("/api/analytics/anomalies/?year=2026&month=9")
        after_keys = [item["anomaly_key"] for item in after_dismiss.data["anomalies"]]
        self.assertNotIn(f"tx:{outlier.id}", after_keys)
        self.assertEqual(after_dismiss.data["summary"]["dismissed_count"], 1)

        # Other user cannot restore alex's dismissal
        self.client.force_authenticate(user=self.other_user)
        other_restore = self.client.post(
            "/api/analytics/anomalies/restore/",
            {"anomaly_key": f"tx:{outlier.id}"},
            format="json",
        )
        self.assertFalse(other_restore.data["restored"])

        # Alex restores it
        self.client.force_authenticate(user=self.user)
        with_dismissed = self.client.get(
            "/api/analytics/anomalies/?year=2026&month=9&include_dismissed=true"
        )
        self.assertIn(
            f"tx:{outlier.id}",
            [item["anomaly_key"] for item in with_dismissed.data["dismissed_anomalies"]],
        )
        restore = self.client.post(
            "/api/analytics/anomalies/restore/",
            {"anomaly_key": f"tx:{outlier.id}"},
            format="json",
        )
        self.assertTrue(restore.data["restored"])
        restored_res = self.client.get("/api/analytics/anomalies/?year=2026&month=9")
        self.assertIn(
            f"tx:{outlier.id}",
            [item["anomaly_key"] for item in restored_res.data["anomalies"]],
        )

    @override_settings(AI_API_KEY="")
    def test_personalized_recommendations_and_goal_acceleration(self):
        UserProfile.objects.create(user=self.user, monthly_income="50000.00")
        SavingsGoal.objects.create(
            user=self.user,
            title="Emergency Fund",
            target_amount="100000.00",
            current_saved="20000.00",
        )
        budget = MonthlyBudget.objects.create(
            user=self.user, year=2026, month=9, amount="35000.00"
        )
        CategoryBudget.objects.create(
            monthly_budget=budget, category="shopping", amount="4000.00"
        )
        self.add_expense(self.user, "Shopping spree", "10000.00", "shopping", "2026-09-10")
        for day in range(1, 7):
            self.add_expense(self.user, f"Snack {day}", "200.00", "food", f"2026-09-0{day}")

        self.client.force_authenticate(user=self.user)
        rec_res = self.client.get("/api/analytics/recommendations/?year=2026&month=9")
        self.assertEqual(rec_res.status_code, 200)
        self.assertTrue(len(rec_res.data["recommendations"]) >= 2)
        self.assertGreater(float(rec_res.data["summary"]["potential_monthly_savings"]), 0)
        self.assertEqual(rec_res.data["active_goal"]["title"], "Emergency Fund")
        self.assertIn("shopping", rec_res.data["combined_simulator_preset"])

        # Simulator accepts combined preset seamlessly
        sim_res = self.client.post(
            "/api/analytics/simulate/",
            {
                "year": 2026,
                "month": 9,
                "category_adjustments": rec_res.data["combined_simulator_preset"],
            },
            format="json",
        )
        self.assertEqual(sim_res.status_code, 200)

        # Explain returns 503 cleanly when AI_API_KEY is unset
        explain_res = self.client.post(
            "/api/analytics/recommendations/explain/",
            {"year": 2026, "month": 9},
            format="json",
        )
        self.assertEqual(explain_res.status_code, 503)
