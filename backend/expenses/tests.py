from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from ai_insights.llm_client import AIProviderError
from .models import Expense, Income
from .receipt_parser import extract_receipt_from_image
from .serializers import ExpenseSerializer


class ExpenseModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="alex",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )

    def test_expense_is_owned_by_user_and_stores_decimal_amount(self):
        expense = Expense.objects.create(
            user=self.user,
            title="Lunch",
            amount=Decimal("250.50"),
            category="food",
            expense_date="2026-09-10",
            payment_method="upi",
        )

        self.assertEqual(expense.user, self.user)
        self.assertEqual(expense.amount, Decimal("250.50"))

    def test_database_rejects_nonpositive_expense_amount(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Expense.objects.create(
                user=self.user,
                title="Invalid",
                amount=Decimal("0.00"),
                category="food",
                expense_date="2026-09-10",
                payment_method="upi",
            )

    def test_expense_serializer_rejects_invalid_category_and_amount(self):
        serializer = ExpenseSerializer(
            data={
                "title": "Invalid",
                "amount": "0.00",
                "category": "not-a-category",
                "expense_date": "2026-09-10",
                "payment_method": "upi",
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("amount", serializer.errors)
        self.assertIn("category", serializer.errors)


class ExpenseApiTests(TestCase):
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

    def expense_data(self, **overrides):
        data = {
            "title": "Office cab",
            "amount": "250.00",
            "category": "transportation",
            "expense_date": "2026-09-10",
            "payment_method": "upi",
            "description": "Ride to office",
            "merchant_name": "Ride service",
        }
        data.update(overrides)
        return data

    def test_expense_endpoints_require_authentication(self):
        self.assertEqual(self.client.get("/api/expenses/").status_code, 401)
        self.assertEqual(
            self.client.post(
                "/api/expenses/", self.expense_data(), format="json"
            ).status_code,
            401,
        )

    def test_crud_scopes_records_to_authenticated_user(self):
        self.client.force_authenticate(user=self.user)
        created = self.client.post(
            "/api/expenses/", self.expense_data(), format="json"
        )

        self.assertEqual(created.status_code, 201)
        expense_id = created.data["id"]
        expense = Expense.objects.get(pk=expense_id)
        self.assertEqual(expense.user, self.user)

        self.client.force_authenticate(user=self.other_user)
        self.assertEqual(
            self.client.get(f"/api/expenses/{expense_id}/").status_code,
            404,
        )

        self.client.force_authenticate(user=self.user)
        updated = self.client.patch(
            f"/api/expenses/{expense_id}/",
            {"amount": "300.00", "title": "Updated cab"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["amount"], "300.00")

        deleted = self.client.delete(f"/api/expenses/{expense_id}/")
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(Expense.objects.filter(pk=expense_id).exists())

    def test_list_filters_search_and_ordering_are_applied(self):
        self.client.force_authenticate(user=self.user)
        self.client.post("/api/expenses/", self.expense_data(), format="json")
        self.client.post(
            "/api/expenses/",
            self.expense_data(
                title="Lunch",
                amount="500.00",
                category="food",
                expense_date="2026-09-11",
                payment_method="cash",
                description="Meal",
                merchant_name="Cafe",
            ),
            format="json",
        )
        self.client.post(
            "/api/expenses/",
            self.expense_data(title="Other user's record"),
            format="json",
        )
        Expense.objects.filter(title="Other user's record").update(user=self.other_user)

        response = self.client.get(
            "/api/expenses/",
            {
                "search": "office",
                "category": "transportation",
                "payment_method": "upi",
                "date_from": "2026-09-01",
                "date_to": "2026-09-30",
                "ordering": "-amount",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["title"], "Office cab")

    def test_list_only_returns_expenses_owned_by_authenticated_user(self):
        Expense.objects.create(
            user=self.user,
            title="Mine",
            amount="10.00",
            category="food",
            expense_date="2026-09-10",
            payment_method="cash",
        )
        Expense.objects.create(
            user=self.other_user,
            title="Theirs",
            amount="20.00",
            category="food",
            expense_date="2026-09-10",
            payment_method="cash",
        )
        self.client.force_authenticate(user=self.user)

        response = self.client.get("/api/expenses/")

        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["title"], "Mine")

    def test_list_orders_by_amount_or_date(self):
        for title, amount, expense_date in (
            ("Earlier", "50.00", "2026-09-01"),
            ("Latest", "10.00", "2026-09-20"),
            ("Middle", "30.00", "2026-09-10"),
        ):
            Expense.objects.create(
                user=self.user,
                title=title,
                amount=amount,
                category="food",
                expense_date=expense_date,
                payment_method="cash",
            )
        self.client.force_authenticate(user=self.user)

        by_amount = self.client.get("/api/expenses/?ordering=-amount")
        by_date = self.client.get("/api/expenses/")

        self.assertEqual(
            [item["title"] for item in by_amount.data["results"]],
            ["Earlier", "Middle", "Latest"],
        )
        self.assertEqual(
            [item["title"] for item in by_date.data["results"]],
            ["Latest", "Middle", "Earlier"],
        )

    def test_invalid_filters_return_validation_error(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            "/api/expenses/",
            {"category": "unknown", "date_from": "2026-10-01", "date_to": "2026-09-01"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("category", response.data)

    def test_category_list_returns_controlled_values(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get("/api/categories/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            {"value": "food", "label": "Food & Dining"},
            response.data["categories"],
        )
        self.assertIn(
            {"value": "upi", "label": "UPI"},
            response.data["payment_methods"],
        )
        self.assertIn(
            {"value": "salary", "label": "Salary"},
            response.data["income_sources"],
        )


class IncomeApiTests(TestCase):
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

    def test_income_crud_is_user_scoped_and_validated(self):
        self.assertEqual(self.client.get("/api/incomes/").status_code, 401)

        other = Income.objects.create(
            user=self.other_user,
            title="Other salary",
            amount=Decimal("90000.00"),
            source="salary",
            income_date="2026-09-01",
        )
        self.client.force_authenticate(user=self.user)

        created = self.client.post(
            "/api/incomes/",
            {
                "title": "Monthly salary",
                "amount": "55000.00",
                "source": "salary",
                "income_date": "2026-09-05",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)

        listing = self.client.get("/api/incomes/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 1)
        self.assertEqual(listing.data["results"][0]["title"], "Monthly salary")
        self.assertEqual(self.client.get(f"/api/incomes/{other.pk}/").status_code, 404)

        invalid = self.client.post(
            "/api/incomes/",
            {
                "title": "Invalid",
                "amount": "0.00",
                "source": "salary",
                "income_date": "2026-09-05",
            },
            format="json",
        )
        self.assertEqual(invalid.status_code, 400)


class AutoCategorizationAndReceiptTests(TestCase):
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

    def test_auto_categorize_uses_keywords_and_user_history(self):
        self.client.force_authenticate(user=self.user)
        kw_res = self.client.post(
            "/api/expenses/suggest-category/",
            {"title": "Swiggy order", "merchant_name": "Swiggy"},
            format="json",
        )
        self.assertEqual(kw_res.status_code, 200)
        self.assertEqual(kw_res.data["suggested_category"], "food")

        # Other user's history must never influence alex
        Expense.objects.create(
            user=self.other_user,
            title="Custom Vendor X",
            merchant_name="Custom Vendor X",
            amount=Decimal("200.00"),
            category="travel",
            expense_date="2026-09-01",
            payment_method="upi",
        )
        Expense.objects.create(
            user=self.user,
            title="Custom Vendor X",
            merchant_name="Custom Vendor X",
            amount=Decimal("150.00"),
            category="education",
            expense_date="2026-09-02",
            payment_method="upi",
        )
        hist_res = self.client.post(
            "/api/expenses/suggest-category/",
            {"title": "Custom Vendor X"},
            format="json",
        )
        self.assertEqual(hist_res.status_code, 200)
        self.assertEqual(hist_res.data["suggested_category"], "education")
        self.assertEqual(hist_res.data["source"], "user_history")

    @override_settings(AI_API_KEY="")
    def test_receipt_text_parser_and_image_unconfigured_guard(self):
        self.client.force_authenticate(user=self.user)

        parsed = self.client.post(
            "/api/expenses/ocr-receipt/",
            {
                "receipt_text": "Paid INR 480.00 to Swiggy via UPI on 2026-09-12. Grand Total: Rs. 480.00"
            },
            format="json",
        )
        self.assertEqual(parsed.status_code, 200)
        self.assertEqual(parsed.data["amount"], "480.00")
        self.assertEqual(parsed.data["expense_date"], "2026-09-12")
        self.assertEqual(parsed.data["payment_method"], "upi")
        self.assertEqual(parsed.data["category"], "food")

        fake_png = SimpleUploadedFile(
            "receipt.png",
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR",
            content_type="image/png",
        )
        img_res = self.client.post(
            "/api/expenses/ocr-receipt/",
            {"file": fake_png},
            format="multipart",
        )
        self.assertEqual(img_res.status_code, 503)

    @override_settings(
        AI_API_KEY="test-key",
        AI_PROVIDER="groq",
        AI_VISION_MODEL="qwen/qwen3.8-27b",
        AI_BASE_URL="",
    )
    @patch("expenses.receipt_parser._http_post_json")
    def test_receipt_vision_uses_supported_groq_model(self, mock_post):
        mock_post.return_value = {
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"title":"Coffee","merchant_name":"Cafe","amount":"35.00",'
                            '"expense_date":"2026-09-10","category":"food",'
                            '"payment_method":"upi","description":"Coffee"}'
                        )
                    }
                }
            ]
        }

        parsed = extract_receipt_from_image(b"image bytes", "image/png", self.user)

        self.assertEqual(parsed["amount"], "35.00")
        self.assertEqual(
            mock_post.call_args.args[0],
            "https://api.groq.com/openai/v1/chat/completions",
        )
        self.assertEqual(
            mock_post.call_args.args[1]["model"],
            "qwen/qwen3.8-27b",
        )

    @override_settings(AI_API_KEY="test-key", AI_PROVIDER="groq")
    @patch("expenses.receipt_parser._http_post_json")
    def test_receipt_vision_rejects_malformed_provider_content(self, mock_post):
        mock_post.return_value = {"choices": [{"message": {"content": None}}]}

        with self.assertRaises(AIProviderError):
            extract_receipt_from_image(b"image bytes", "image/png", self.user)

    def test_duplicate_submissions_and_out_of_range_dates_are_handled_safely(self):
        self.client.force_authenticate(user=self.user)
        payload = {
            "title": "Morning coffee",
            "amount": "140.00",
            "category": "food",
            "expense_date": "2026-09-10",
            "payment_method": "upi",
        }
        first = self.client.post(
            "/api/expenses/",
            payload,
            format="json",
            HTTP_IDEMPOTENCY_KEY="coffee-req-1",
        )
        second = self.client.post(
            "/api/expenses/",
            payload,
            format="json",
            HTTP_IDEMPOTENCY_KEY="coffee-req-1",
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(Expense.objects.filter(user=self.user).count(), 1)

        bad_date = self.client.post(
            "/api/expenses/",
            {**payload, "title": "Far future", "expense_date": "9999-12-31"},
            format="json",
        )
        self.assertEqual(bad_date.status_code, 400)
        self.assertIn("expense_date", bad_date.data)

    def test_receipt_upload_rejects_spoofed_content_type_and_empty_files(self):
        self.client.force_authenticate(user=self.user)
        spoofed = SimpleUploadedFile(
            "fake.png",
            b"<script>alert(1)</script>",
            content_type="image/png",
        )
        res = self.client.post(
            "/api/expenses/ocr-receipt/",
            {"file": spoofed},
            format="multipart",
        )
        self.assertEqual(res.status_code, 400)

        empty_txt = SimpleUploadedFile("note.txt", b"", content_type="text/plain")
        empty_res = self.client.post(
            "/api/expenses/ocr-receipt/",
            {"file": empty_txt},
            format="multipart",
        )
        self.assertEqual(empty_res.status_code, 400)

    @override_settings(AI_API_KEY="test-key", AI_PROVIDER="groq")
    @patch("expenses.receipt_parser._http_post_json")
    def test_receipt_vision_falls_back_when_ocr_date_is_malformed(self, mock_post):
        mock_post.return_value = {
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"title":"Cafe","merchant_name":"Cafe","amount":"50.00",'
                            '"expense_date":"9999-99-99","category":"food",'
                            '"payment_method":"upi","description":"Coffee"}'
                        )
                    }
                }
            ]
        }
        parsed = extract_receipt_from_image(b"image bytes", "image/png", self.user)
        self.assertRegex(parsed["expense_date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertNotEqual(parsed["expense_date"], "9999-99-99")
