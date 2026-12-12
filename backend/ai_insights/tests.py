import json
from datetime import date
from decimal import Decimal
from urllib.error import HTTPError, URLError
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from budgets.models import MonthlyBudget
from expenses.models import Expense

from .context_builder import build_financial_context
from .llm_client import (
    AIAuthError,
    AIProviderError,
    AIRateLimitError,
    _http_post_json,
)
from .models import ChatSession

User = get_user_model()


class AIChatbotTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="alex",
            email="alex@example.com",
            password="A-safe-password-9842!",
        )
        self.other_user = User.objects.create_user(
            username="sam",
            email="sam@example.com",
            password="A-safe-password-9842!",
        )
        self.client = APIClient()

    def test_context_builder_is_strictly_user_scoped_and_calculates_exact_totals(self):
        today = date(2026, 9, 15)
        MonthlyBudget.objects.create(
            user=self.user, year=2026, month=9, amount=Decimal("2000.00")
        )
        Expense.objects.create(
            user=self.user,
            title="Fresh groceries",
            amount=Decimal("650.00"),
            category="food",
            expense_date="2026-09-10",
            payment_method="upi",
            merchant_name="FreshMart",
        )
        Expense.objects.create(
            user=self.other_user,
            title="Secret yacht",
            amount=Decimal("99000.00"),
            category="entertainment",
            expense_date="2026-09-11",
            payment_method="credit_card",
        )

        context = build_financial_context(
            self.user,
            message_text="How much did I spend at FreshMart?",
            reference_date=today,
        )

        self.assertEqual(context["current_month_summary"]["monthly_expenses"], "650.00")
        self.assertEqual(context["current_month_summary"]["remaining_budget"], "1350.00")
        self.assertEqual(context["keyword_matches"]["total_matched_amount"], "650.00")
        serialized = json.dumps(context)
        self.assertNotIn("Secret yacht", serialized)
        self.assertNotIn("99000.00", serialized)

    @override_settings(AI_API_KEY="")
    def test_chat_returns_503_when_api_key_not_configured(self):
        self.assertEqual(self.client.get("/api/ai/status/").status_code, 401)
        self.client.force_authenticate(user=self.user)

        status_res = self.client.get("/api/ai/status/")
        self.assertEqual(status_res.status_code, 200)
        self.assertFalse(status_res.data["configured"])

        chat_res = self.client.post(
            "/api/ai/chat/",
            {"message": "Where did I spend the most money this month?"},
            format="json",
        )
        self.assertEqual(chat_res.status_code, 503)
        self.assertEqual(ChatSession.objects.count(), 0)

    @override_settings(
        AI_API_KEY="test-key",
        AI_PROVIDER="groq",
        AI_MODEL="llama-3.3-70b-versatile",
        AI_BASE_URL="",
    )
    @patch("ai_insights.llm_client._http_post_json")
    def test_chat_persists_grounded_history_and_enforces_user_isolation(self, mock_post):
        Expense.objects.create(
            user=self.user,
            title="Dinner",
            amount=Decimal("450.00"),
            category="food",
            expense_date=date.today(),
            payment_method="upi",
        )
        mock_post.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "You spent ₹450.00 on Food & Dining this month."
                    }
                }
            ]
        }

        self.client.force_authenticate(user=self.user)
        first = self.client.post(
            "/api/ai/chat/",
            {"message": "Where did I spend the most money this month?"},
            format="json",
        )
        self.assertEqual(first.status_code, 200)
        status_response = self.client.get("/api/ai/status/")
        self.assertTrue(status_response.data["configured"])
        self.assertEqual(status_response.data["provider"], "groq")
        self.assertNotIn("api_key", status_response.data)
        self.assertNotIn("GROQ_API_KEY", status_response.data)
        session_id = first.data["session_id"]
        self.assertEqual(
            first.data["assistant_message"]["content"],
            "You spent ₹450.00 on Food & Dining this month.",
        )

        # Verify Groq endpoint & Python-calculated figure included in prompt sent to LLM
        sent_url = mock_post.call_args.args[0]
        sent_payload = mock_post.call_args.args[1]
        self.assertEqual(sent_url, "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(sent_payload["model"], "llama-3.3-70b-versatile")
        self.assertEqual(sent_payload["max_completion_tokens"], 700)
        self.assertEqual(
            mock_post.call_args.args[2]["Authorization"],
            "Bearer test-key",
        )
        prompt_text = sent_payload["messages"][-1]["content"]
        self.assertIn("450.00", prompt_text)
        self.assertIn("<verified_financial_json>", prompt_text)
        self.assertIn("<untrusted_user_question>", prompt_text)
        self.assertIn("untrusted data", sent_payload["messages"][0]["content"])

        # Follow-up turn in same session sends conversation history
        second = self.client.post(
            "/api/ai/chat/",
            {"message": "Compare with last month", "session_id": session_id},
            format="json",
        )
        self.assertEqual(second.status_code, 200)
        follow_payload = mock_post.call_args.args[1]
        self.assertGreaterEqual(len(follow_payload["messages"]), 4)

        # Another user cannot read, append to, or delete this session
        self.client.force_authenticate(user=self.other_user)
        self.assertEqual(self.client.get(f"/api/ai/sessions/{session_id}/").status_code, 404)
        self.assertEqual(
            self.client.post(
                "/api/ai/chat/",
                {"message": "Steal info", "session_id": session_id},
                format="json",
            ).status_code,
            404,
        )
        self.assertEqual(self.client.delete(f"/api/ai/sessions/{session_id}/").status_code, 404)

    @override_settings(AI_API_KEY="test-key", AI_PROVIDER="openai", AI_MODEL="gpt-4o-mini")
    @patch("ai_insights.llm_client._http_post_json")
    def test_chat_handles_upstream_rate_limit_gracefully(self, mock_post):
        mock_post.side_effect = AIRateLimitError("Rate limited")
        self.client.force_authenticate(user=self.user)

        res = self.client.post(
            "/api/ai/chat/",
            {"message": "How much can I save next month?"},
            format="json",
        )
        self.assertEqual(res.status_code, 429)
        self.assertEqual(ChatSession.objects.count(), 0)

    def test_provider_auth_limit_and_network_errors_are_classified(self):
        error_cases = (
            (401, AIAuthError),
            (403, AIAuthError),
            (429, AIRateLimitError),
            (500, AIProviderError),
        )
        for status_code, expected_error in error_cases:
            with self.subTest(status_code=status_code):
                upstream_error = HTTPError(
                    "https://api.groq.com/openai/v1/chat/completions",
                    status_code,
                    "Upstream error",
                    {},
                    None,
                )
                with patch(
                    "urllib.request.urlopen",
                    side_effect=upstream_error,
                ):
                    with self.assertRaises(expected_error):
                        _http_post_json("https://example.test", {}, {}, 1)

        with patch("urllib.request.urlopen", side_effect=URLError("offline")):
            with self.assertRaises(AIProviderError):
                _http_post_json("https://example.test", {}, {}, 1)

    @override_settings(AI_API_KEY="test-key", AI_PROVIDER="groq")
    @patch("ai_insights.llm_client._http_post_json")
    def test_chat_maps_malformed_provider_content_to_gateway_error(self, mock_post):
        mock_post.return_value = {"choices": [{"message": {"content": None}}]}
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            "/api/ai/chat/",
            {"message": "Summarize my spending."},
            format="json",
        )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.data["detail"], "The AI provider returned an empty response.")
        self.assertEqual(ChatSession.objects.count(), 0)
