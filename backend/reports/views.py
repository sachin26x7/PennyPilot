from django.http import HttpResponse
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ai_insights.llm_client import (
    AIAuthError,
    AINotConfiguredError,
    AIProviderError,
    AIRateLimitError,
    generate_grounded_reply,
)
from ai_insights.throttles import AIChatRateThrottle

from .exporters import (
    build_expenses_csv,
    build_monthly_pdf_bytes,
    build_monthly_report_data,
)
from .health_score import compute_financial_health_score
from .recurring import detect_recurring_expenses
from .serializers import CsvExportQuerySerializer, ReportPeriodQuerySerializer


class HealthScoreView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = ReportPeriodQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        data = compute_financial_health_score(
            request.user,
            year=params.get("year"),
            month=params.get("month"),
            reference_date=params.get("as_of"),
        )
        return Response(data)


class RecurringExpensesView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = ReportPeriodQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        data = detect_recurring_expenses(
            request.user,
            reference_date=params.get("as_of"),
        )
        return Response(data)


class MonthlyReportView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = ReportPeriodQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        data = build_monthly_report_data(
            request.user,
            year=params.get("year"),
            month=params.get("month"),
            reference_date=params.get("as_of"),
        )
        return Response(data)


class MonthlyReportAISummaryView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIChatRateThrottle]

    def post(self, request):
        serializer = ReportPeriodQuerySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        report_data = build_monthly_report_data(
            request.user,
            year=params.get("year"),
            month=params.get("month"),
            reference_date=params.get("as_of"),
        )
        question = (
            "Write a concise executive monthly financial report summary highlighting "
            "spending, budget health score, recurring obligations, and top priority action "
            "using only the Python-verified JSON figures."
        )
        try:
            summary = generate_grounded_reply(
                user_message=question,
                financial_context={"monthly_report": report_data},
            )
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

        return Response({"ai_summary": summary, "report": report_data})


class ExportExpensesCSVView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = CsvExportQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        csv_body, filename = build_expenses_csv(
            request.user,
            year=params.get("year"),
            month=params.get("month"),
            category=params.get("category") or None,
            payment_method=params.get("payment_method") or None,
            date_from=params.get("date_from"),
            date_to=params.get("date_to"),
            search=params.get("search") or None,
        )
        response = HttpResponse(csv_body, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class ExportMonthlyPDFView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = ReportPeriodQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        report_data = build_monthly_report_data(
            request.user,
            year=params.get("year"),
            month=params.get("month"),
            reference_date=params.get("as_of"),
        )
        full_name = (
            f"{request.user.first_name} {request.user.last_name}".strip()
            or request.user.username
        )
        pdf_bytes = build_monthly_pdf_bytes(report_data, account_label=full_name)
        period = report_data["period"]
        filename = f"monevia-report-{period['year']}-{period['month']:02d}.pdf"
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
