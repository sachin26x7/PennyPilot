from datetime import timedelta
import hashlib
import os

from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from ai_insights.llm_client import AIError, ai_error_response
from ai_insights.throttles import AIChatRateThrottle

from .categorizer import suggest_expense_category
from .models import Expense, ExpenseCategory, Income, IncomeSource, PaymentMethod
from .pagination import ExpensePagination
from .receipt_parser import extract_receipt_from_image, parse_receipt_text
from .serializers import (
    ExpenseQuerySerializer,
    ExpenseSerializer,
    IncomeQuerySerializer,
    IncomeSerializer,
    ReceiptOCRSerializer,
    SuggestCategorySerializer,
)

MAX_RECEIPT_UPLOAD_BYTES = 5 * 1024 * 1024
DUPLICATE_WINDOW_SECONDS = 10


def _sniff_receipt_mime(raw_bytes, filename):
    """Validate receipt upload extension and binary magic bytes server-side."""
    if not raw_bytes:
        return None
    ext = os.path.splitext((filename or "").strip().lower())[1]
    if ext in {".jpg", ".jpeg"} and raw_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if ext == ".png" and raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if (
        ext == ".webp"
        and len(raw_bytes) >= 12
        and raw_bytes[:4] == b"RIFF"
        and raw_bytes[8:12] == b"WEBP"
    ):
        return "image/webp"
    if ext == ".pdf" and raw_bytes.startswith(b"%PDF-"):
        return "application/pdf"
    if ext == ".txt" and b"\x00" not in raw_bytes:
        try:
            raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return None
        return "text/plain"
    return None


def _handle_idempotent_create(viewset, request, model_cls, scope, dedup_fields):
    """Prevent duplicate records from rapid resubmissions or Idempotency-Key replays."""
    raw_key = (request.headers.get("Idempotency-Key") or "").strip()[:128]
    cache_key = None
    if raw_key:
        digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:32]
        cache_key = f"idem:{scope}:{request.user.pk}:{digest}"
        cached = cache.get(cache_key)
        if cached is not None:
            return Response(cached, status=status.HTTP_200_OK)

    serializer = viewset.get_serializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    cutoff = timezone.now() - timedelta(seconds=DUPLICATE_WINDOW_SECONDS)
    lookup = {
        "user": request.user,
        "created_at__gte": cutoff,
        **{field: serializer.validated_data[field] for field in dedup_fields},
    }
    recent_duplicate = model_cls.objects.filter(**lookup).first()
    if recent_duplicate is not None:
        return Response(
            viewset.get_serializer(recent_duplicate).data,
            status=status.HTTP_200_OK,
        )

    viewset.perform_create(serializer)
    headers = viewset.get_success_headers(serializer.data)
    if cache_key:
        cache.set(cache_key, serializer.data, timeout=300)
    return Response(serializer.data, status=status.HTTP_201_CREATED, headers=headers)


class ExpenseViewSet(viewsets.ModelViewSet):
    serializer_class = ExpenseSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = ExpensePagination

    def get_queryset(self):
        queryset = Expense.objects.filter(user=self.request.user)
        filters = ExpenseQuerySerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        values = filters.validated_data

        if search := values.get("search"):
            queryset = queryset.filter(
                Q(title__icontains=search)
                | Q(description__icontains=search)
                | Q(merchant_name__icontains=search)
            )
        if category := values.get("category"):
            queryset = queryset.filter(category=category)
        if payment_method := values.get("payment_method"):
            queryset = queryset.filter(payment_method=payment_method)
        if date_from := values.get("date_from"):
            queryset = queryset.filter(expense_date__gte=date_from)
        if date_to := values.get("date_to"):
            queryset = queryset.filter(expense_date__lte=date_to)

        ordering = values.get("ordering")
        if ordering == "date":
            return queryset.order_by("expense_date", "id")
        if ordering == "-date":
            return queryset.order_by("-expense_date", "-id")
        if ordering == "amount":
            return queryset.order_by("amount", "id")
        if ordering == "-amount":
            return queryset.order_by("-amount", "-id")
        return queryset

    def create(self, request, *args, **kwargs):
        return _handle_idempotent_create(
            self,
            request,
            Expense,
            "expense",
            ("title", "amount", "category", "expense_date", "payment_method"),
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class CategoryListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(
            {
                "categories": [
                    {"value": value, "label": label}
                    for value, label in ExpenseCategory.choices
                ],
                "payment_methods": [
                    {"value": value, "label": label}
                    for value, label in PaymentMethod.choices
                ],
                "income_sources": [
                    {"value": value, "label": label}
                    for value, label in IncomeSource.choices
                ],
            }
        )


class IncomeViewSet(viewsets.ModelViewSet):
    serializer_class = IncomeSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = ExpensePagination

    def get_queryset(self):
        queryset = Income.objects.filter(user=self.request.user)
        filters = IncomeQuerySerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        values = filters.validated_data

        if search := values.get("search"):
            queryset = queryset.filter(
                Q(title__icontains=search) | Q(description__icontains=search)
            )
        if source := values.get("source"):
            queryset = queryset.filter(source=source)
        if date_from := values.get("date_from"):
            queryset = queryset.filter(income_date__gte=date_from)
        if date_to := values.get("date_to"):
            queryset = queryset.filter(income_date__lte=date_to)

        ordering = values.get("ordering")
        if ordering == "date":
            return queryset.order_by("income_date", "id")
        if ordering == "-date":
            return queryset.order_by("-income_date", "-id")
        if ordering == "amount":
            return queryset.order_by("amount", "id")
        if ordering == "-amount":
            return queryset.order_by("-amount", "-id")
        return queryset

    def create(self, request, *args, **kwargs):
        return _handle_idempotent_create(
            self,
            request,
            Income,
            "income",
            ("title", "amount", "source", "income_date"),
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class SuggestCategoryView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = SuggestCategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        suggestion = suggest_expense_category(
            request.user,
            title=serializer.validated_data["title"],
            merchant_name=serializer.validated_data["merchant_name"],
            description=serializer.validated_data["description"],
        )
        return Response(suggestion)


class ReceiptOCRView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_classes = [AIChatRateThrottle]

    def post(self, request):
        serializer = ReceiptOCRSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        receipt_text = serializer.validated_data.get("receipt_text", "").strip()
        uploaded = serializer.validated_data.get("file")

        if uploaded is not None:
            if uploaded.size <= 0:
                return Response(
                    {"detail": "Uploaded receipt file is empty."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if uploaded.size > MAX_RECEIPT_UPLOAD_BYTES:
                return Response(
                    {"detail": "Receipt file must be 5 MB or smaller."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            raw_bytes = uploaded.read()
            detected_mime = _sniff_receipt_mime(raw_bytes, uploaded.name)
            if detected_mime is None:
                return Response(
                    {
                        "detail": (
                            "Unsupported or mismatched file format. "
                            "Upload a valid JPG, PNG, WEBP, PDF, or UTF-8 TXT file."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if detected_mime == "text/plain":
                decoded = raw_bytes.decode("utf-8")
                return Response(parse_receipt_text(decoded, request.user))

            try:
                parsed = extract_receipt_from_image(raw_bytes, detected_mime, request.user)
            except AIError as exc:
                return ai_error_response(exc)
            return Response(parsed)

        return Response(parse_receipt_text(receipt_text, request.user))
