import base64
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
import re

from django.conf import settings
from django.utils import timezone

from ai_insights.llm_client import AINotConfiguredError, AIProviderError, _http_post_json

from .categorizer import suggest_expense_category
from .models import ExpenseCategory, PaymentMethod

AMOUNT_LABEL_RE = re.compile(
    r"(?:grand\s*total|net\s*(?:amount|payable)|total\s*(?:amount|payable|paid|due)?|amount\s*paid|debited\s*(?:by|for)|paid)\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
    re.IGNORECASE,
)
CURRENCY_NUM_RE = re.compile(
    r"(?:rs\.?|inr|₹)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
    re.IGNORECASE,
)
DATE_PATTERNS = [
    (re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"), "%Y-%m-%d"),
    (re.compile(r"\b(\d{2}/\d{2}/\d{4})\b"), "%d/%m/%Y"),
    (re.compile(r"\b(\d{2}-\d{2}-\d{4})\b"), "%d-%m-%Y"),
    (re.compile(r"\b(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b"), None),
]


def _parse_amount(text):
    labeled = AMOUNT_LABEL_RE.findall(text)
    candidates = labeled or CURRENCY_NUM_RE.findall(text)
    parsed = []
    for raw in candidates:
        try:
            val = Decimal(raw.replace(",", ""))
            if val > 0:
                parsed.append(val)
        except InvalidOperation:
            continue
    if not parsed:
        return None
    # Labeled totals usually place the final total last or largest
    chosen = max(parsed) if not labeled else parsed[-1]
    return format(chosen.quantize(Decimal("0.01")), ".2f")


def _parse_date(text):
    for pattern, fmt in DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        raw = match.group(1)
        if fmt:
            try:
                return datetime.strptime(raw, fmt).date().isoformat()
            except ValueError:
                continue
        else:
            for candidate_fmt in ("%d %b %Y", "%d %B %Y"):
                try:
                    return datetime.strptime(raw, candidate_fmt).date().isoformat()
                except ValueError:
                    continue
    return timezone.localdate().isoformat()


def _detect_payment_method(text):
    low = text.lower()
    if any(tok in low for tok in ("upi", "gpay", "phonepe", "paytm", "bhim", "@ok", "@ybl")):
        return PaymentMethod.UPI
    if "credit card" in low or "cc " in low or "visa" in low or "mastercard" in low:
        return PaymentMethod.CREDIT_CARD
    if "debit card" in low or "atm card" in low:
        return PaymentMethod.DEBIT_CARD
    if "netbanking" in low or "net banking" in low or "neft" in low or "imps" in low:
        return PaymentMethod.NET_BANKING
    if "wallet" in low:
        return PaymentMethod.WALLET
    if "cash" in low:
        return PaymentMethod.CASH
    return PaymentMethod.UPI


def _extract_merchant_and_title(text):
    # Check UPI / bank alert phrasing first: "paid to Swiggy" / "at Starbucks"
    upi_match = re.search(
        r"(?:paid\s+to|transferred\s+to|spent\s+at|at)\s+([A-Za-z0-9&.\-\s]{2,48})",
        text,
        re.IGNORECASE,
    )
    if upi_match:
        merchant = re.split(r"\b(?:on|via|using|ref|for|dated)\b", upi_match.group(1), flags=re.IGNORECASE)[0].strip(" .,-")
        if len(merchant) >= 2:
            return merchant, merchant

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines[:5]:
        cleaned = re.sub(r"[^A-Za-z0-9\s&.'\-]", " ", line).strip()
        # Skip pure numbers, dates, phone lines, or generic words
        if len(cleaned) >= 3 and not cleaned.isdigit() and cleaned.lower() not in (
            "receipt", "tax invoice", "invoice", "bill", "gst invoice"
        ):
            return cleaned[:120], cleaned[:120]

    return "Scanned receipt", ""


def parse_receipt_text(raw_text, user):
    """Parse pasted receipt / UPI alert text into structured expense draft fields."""
    text = (raw_text or "").strip()
    title, merchant = _extract_merchant_and_title(text)
    amount = _parse_amount(text)
    expense_date = _parse_date(text)
    payment_method = _detect_payment_method(text)
    cat_info = suggest_expense_category(
        user, title=title, merchant_name=merchant, description=text[:300]
    )

    return {
        "source": "text_parser",
        "title": title,
        "merchant_name": merchant,
        "amount": amount,
        "expense_date": expense_date,
        "category": cat_info["suggested_category"],
        "category_confidence": cat_info["confidence"],
        "payment_method": payment_method,
        "description": text[:400],
    }


def _strip_json_fences(raw):
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def extract_receipt_from_image(file_bytes, mime_type, user):
    """Use configured multimodal LLM vision API to extract fields from a receipt image/PDF."""
    api_key = settings.AI_API_KEY
    if not api_key:
        raise AINotConfiguredError(
            "Image receipt OCR requires GROQ_API_KEY (or AI_API_KEY for compatibility), "
            "or paste the receipt/UPI text directly into Quick Paste."
        )

    b64 = base64.b64encode(file_bytes).decode("ascii")
    prompt = (
        "Extract receipt fields and return ONLY valid JSON with these exact keys: "
        '{"title": string, "merchant_name": string, "amount": "0.00" or null, '
        '"expense_date": "YYYY-MM-DD" or null, '
        f'"category": one of {list(ExpenseCategory.values)}, '
        f'"payment_method": one of {list(PaymentMethod.values)}, '
        '"description": short summary of line items}. '
        "Never invent numbers not visible on the receipt."
    )

    provider = settings.AI_PROVIDER
    model = getattr(settings, "AI_VISION_MODEL", "") or settings.AI_MODEL
    timeout = settings.AI_TIMEOUT_SECONDS

    default_base = (
        "https://api.groq.com/openai/v1"
        if provider == "groq"
        else "https://api.openai.com/v1"
    )
    base = settings.AI_BASE_URL.rstrip("/") or default_base
    url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                ],
            }
        ],
        "temperature": 0.1,
        "max_completion_tokens": 400,
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "PennyPilot-AI/1.0",
        "Authorization": f"Bearer {api_key}",
    }
    resp = _http_post_json(url, payload, headers, timeout)
    try:
        raw_out = resp["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AIProviderError("Receipt OCR returned an empty response.") from exc

    if not isinstance(raw_out, str) or not raw_out.strip():
        raise AIProviderError("Receipt OCR returned an empty response.")

    try:
        parsed = json.loads(_strip_json_fences(raw_out))
    except json.JSONDecodeError as exc:
        raise AIProviderError("Receipt OCR output could not be parsed cleanly.") from exc

    title = str(parsed.get("title") or parsed.get("merchant_name") or "Scanned receipt")[:160]
    merchant = str(parsed.get("merchant_name") or "")[:160]
    raw_amt = parsed.get("amount")
    amount = None
    if raw_amt not in (None, ""):
        try:
            dec = Decimal(str(raw_amt).replace(",", ""))
            if dec > 0:
                amount = format(dec.quantize(Decimal("0.01")), ".2f")
        except InvalidOperation:
            amount = None

    raw_date = str(parsed.get("expense_date") or "").strip()
    try:
        parsed_date = datetime.strptime(raw_date, "%Y-%m-%d").date()
        if parsed_date.year < 1900 or parsed_date.year > 9998:
            raise ValueError("Out-of-range OCR date")
        expense_date = parsed_date.isoformat()
    except ValueError:
        expense_date = timezone.localdate().isoformat()
    category = parsed.get("category")
    if category not in ExpenseCategory.values:
        category = suggest_expense_category(
            user, title=title, merchant_name=merchant, description=str(parsed.get("description") or "")
        )["suggested_category"]

    payment_method = parsed.get("payment_method")
    if payment_method not in PaymentMethod.values:
        payment_method = PaymentMethod.UPI

    return {
        "source": "vision_ocr",
        "title": title,
        "merchant_name": merchant,
        "amount": amount,
        "expense_date": expense_date,
        "category": category,
        "category_confidence": 0.9,
        "payment_method": payment_method,
        "description": str(parsed.get("description") or "")[:400],
    }
