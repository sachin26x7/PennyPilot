from django.db.models import Q
from rest_framework import permissions, status, viewsets
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from ai_insights.llm_client import (
    AIAuthError,
    AINotConfiguredError,
    AIProviderError,
    AIRateLimitError,
)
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
            if uploaded.size > 5 * 1024 * 1024:
                return Response(
                    {"detail": "Receipt file must be 5 MB or smaller."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            content_type = (uploaded.content_type or "").lower()
            raw_bytes = uploaded.read()

            if content_type.startswith("text/") or uploaded.name.lower().endswith(".txt"):
                decoded = raw_bytes.decode("utf-8", errors="replace")
                return Response(parse_receipt_text(decoded, request.user))

            allowed_vision_types = {
                "image/jpeg",
                "image/jpg",
                "image/png",
                "image/webp",
                "application/pdf",
            }
            if content_type not in allowed_vision_types:
                return Response(
                    {"detail": "Unsupported file format. Upload JPG, PNG, WEBP, PDF, or TXT."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            mime = "image/jpeg" if content_type == "image/jpg" else content_type
            try:
                parsed = extract_receipt_from_image(raw_bytes, mime, request.user)
            except AINotConfiguredError as exc:
                return Response(
                    {"detail": str(exc)},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            except AIRateLimitError as exc:
                return Response(
                    {"detail": str(exc)},
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )
            except (AIAuthError, AIProviderError) as exc:
                return Response(
                    {"detail": str(exc)},
                    status=status.HTTP_502_BAD_GATEWAY,
                )
            return Response(parsed)

        return Response(parse_receipt_text(receipt_text, request.user))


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
            if uploaded.size > 5 * 1024 * 1024:
                return Response(
                    {"detail": "Receipt file must be 5 MB or smaller."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            content_type = (uploaded.content_type or "").lower()
            raw_bytes = uploaded.read()

            if content_type.startswith("text/") or uploaded.name.lower().endswith(".txt"):
                decoded = raw_bytes.decode("utf-8", errors="replace")
                return Response(parse_receipt_text(decoded, request.user))

            allowed_vision_types = {
                "image/jpeg",
                "image/jpg",
                "image/png",
                "image/webp",
                "application/pdf",
            }
            if content_type not in allowed_vision_types:
                return Response(
                    {"detail": "Unsupported file format. Upload JPG, PNG, WEBP, PDF, or TXT."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            mime = "image/jpeg" if content_type == "image/jpg" else content_type
            try:
                parsed = extract_receipt_from_image(raw_bytes, mime, request.user)
            except AINotConfiguredError as exc:
                return Response(
                    {"detail": str(exc)},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            except AIRateLimitError as exc:
                return Response(
                    {"detail": str(exc)},
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )
            except (AIAuthError, AIProviderError) as exc:
                return Response(
                    {"detail": str(exc)},
                    status=status.HTTP_502_BAD_GATEWAY,
                )
            return Response(parsed)

        return Response(parse_receipt_text(receipt_text, request.user))
