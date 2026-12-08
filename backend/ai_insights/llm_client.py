import json
import urllib.error
import urllib.request

from django.conf import settings


class AIError(Exception):
    """Base error for AI provider interactions."""


class AINotConfiguredError(AIError):
    """Raised when no LLM API key is configured in environment variables."""


class AIRateLimitError(AIError):
    """Raised when the upstream LLM provider rate limits the request."""


class AIAuthError(AIError):
    """Raised when upstream LLM credentials are rejected."""


class AIProviderError(AIError):
    """Raised when the upstream LLM request fails or returns invalid data."""


SYSTEM_INSTRUCTION = (
    "You are PennyPilot's personal finance analyst. You answer questions strictly using the "
    "verified Python-calculated INR financial context provided in JSON.\n"
    "Rules:\n"
    "1. Never invent, guess, or alter transaction titles, dates, categories, or monetary numbers.\n"
    "2. Quote exact INR figures (using ₹) from the supplied JSON context.\n"
    "3. If a figure (such as monthly_income, monthly_budget, or next_month_forecast) is null or "
    "missing, clearly state that it is not set or lacks sufficient history rather than estimating it.\n"
    "4. Keep responses concise, structured, helpful, and directly grounded in the user's data."
)


def get_ai_status():
    return {
        "configured": bool(settings.AI_API_KEY),
        "provider": settings.AI_PROVIDER,
        "model": settings.AI_MODEL,
    }


def _http_post_json(url, payload, headers, timeout):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise AIRateLimitError("The AI provider is temporarily rate-limited. Please try again shortly.") from exc
        if exc.code in (401, 403):
            raise AIAuthError("The AI provider rejected the configured API credentials.") from exc
        raise AIProviderError(f"The AI provider returned an error (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise AIProviderError("Could not reach the AI provider. Please try again.") from exc
    except json.JSONDecodeError as exc:
        raise AIProviderError("The AI provider returned an unreadable response.") from exc


def generate_grounded_reply(user_message, financial_context, history=None):
    """Send grounded prompt and conversation history to the configured LLM provider (Groq/OpenAI)."""
    api_key = settings.AI_API_KEY
    if not api_key:
        raise AINotConfiguredError(
            "AI assistant is not configured on the server. Set GROQ_API_KEY "
            "(or AI_API_KEY for compatibility) in the backend environment."
        )

    provider = settings.AI_PROVIDER
    model = settings.AI_MODEL
    timeout = settings.AI_TIMEOUT_SECONDS
    history = history or []

    context_block = json.dumps(financial_context, ensure_ascii=False)
    grounded_prompt = (
        f"Verified User Financial Context (JSON):\n{context_block}\n\n"
        f"User Question: {user_message}"
    )

    default_base = (
        "https://api.groq.com/openai/v1"
        if provider == "groq"
        else "https://api.openai.com/v1"
    )
    base = settings.AI_BASE_URL.rstrip("/") or default_base
    url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"

    messages = [{"role": "system", "content": SYSTEM_INSTRUCTION}]
    for msg in history[-6:]:
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": grounded_prompt})

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": 700,
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "PennyPilot-AI/1.0",
        "Authorization": f"Bearer {api_key}",
    }
    data = _http_post_json(url, payload, headers, timeout)
    try:
        text = data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise AIProviderError("The AI provider returned an empty response.") from exc
    return text
