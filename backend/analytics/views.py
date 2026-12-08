from rest_framework import permissions, status, viewsets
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
from budgets.models import FinancialScenario

from .anomaly_detector import detect_anomalies
from .ml_forecast import get_expense_forecast
from .models import AnomalyDismissal
from .recommendations import generate_saving_recommendations
from .serializers import (
    AnomalyDismissSerializer,
    AnomalyQuerySerializer,
    AnomalyRestoreSerializer,
    DashboardQuerySerializer,
    FinancialScenarioSerializer,
    ForecastQuerySerializer,
    RecommendationQuerySerializer,
    SimulateInputSerializer,
    YearlyQuerySerializer,
)
from .services import get_dashboard_data, get_yearly_analytics
from .simulator import simulate_financial_scenario


class DashboardView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = DashboardQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = get_dashboard_data(request.user, **serializer.validated_data)
        return Response(data)


class YearlyAnalyticsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = YearlyQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = get_yearly_analytics(request.user, **serializer.validated_data)
        return Response(data)


class ExpenseForecastView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = ForecastQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = get_expense_forecast(
            request.user,
            reference_date=serializer.validated_data.get("as_of"),
        )
        return Response(data)


class SimulateFinancialView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = SimulateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = simulate_financial_scenario(request.user, **serializer.validated_data)
        return Response(result, status=status.HTTP_200_OK)


class SimulateExplainView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIChatRateThrottle]

    def post(self, request):
        serializer = SimulateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = simulate_financial_scenario(request.user, **serializer.validated_data)

        question = (
            "Briefly explain the trade-offs, monthly savings gain, and goal timeline "
            "for this Python-calculated financial simulation without inventing any numbers."
        )
        try:
            explanation = generate_grounded_reply(
                user_message=question,
                financial_context={"simulation_result": result},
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

        return Response({"explanation": explanation, "simulation": result})


class FinancialScenarioViewSet(viewsets.ModelViewSet):
    serializer_class = FinancialScenarioSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return FinancialScenario.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class AnomaliesView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = AnomalyQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        data = detect_anomalies(
            request.user,
            year=params.get("year"),
            month=params.get("month"),
            include_dismissed=params.get("include_dismissed", False),
            reference_date=params.get("as_of"),
        )
        return Response(data)


class AnomalyDismissView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = AnomalyDismissSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record, _ = AnomalyDismissal.objects.update_or_create(
            user=request.user,
            anomaly_key=serializer.validated_data["anomaly_key"],
            defaults={"reason": serializer.validated_data["reason"]},
        )
        return Response(
            {
                "anomaly_key": record.anomaly_key,
                "reason": record.reason,
                "dismissed_at": record.dismissed_at,
            },
            status=status.HTTP_200_OK,
        )


class AnomalyRestoreView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = AnomalyRestoreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        deleted_count, _ = AnomalyDismissal.objects.filter(
            user=request.user,
            anomaly_key=serializer.validated_data["anomaly_key"],
        ).delete()
        return Response(
            {
                "anomaly_key": serializer.validated_data["anomaly_key"],
                "restored": deleted_count > 0,
            },
            status=status.HTTP_200_OK,
        )


class RecommendationsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = RecommendationQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        data = generate_saving_recommendations(
            request.user,
            year=params.get("year"),
            month=params.get("month"),
            reference_date=params.get("as_of"),
        )
        return Response(data)


class RecommendationsExplainView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIChatRateThrottle]

    def post(self, request):
        serializer = RecommendationQuerySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        rec_data = generate_saving_recommendations(
            request.user,
            year=params.get("year"),
            month=params.get("month"),
            reference_date=params.get("as_of"),
        )
        anomaly_data = detect_anomalies(
            request.user,
            year=params.get("year"),
            month=params.get("month"),
            reference_date=params.get("as_of"),
        )

        question = (
            "Summarize a practical 3-step action plan from these Python-calculated "
            "saving recommendations and unusual expense alerts without inventing any figures."
        )
        try:
            explanation = generate_grounded_reply(
                user_message=question,
                financial_context={
                    "saving_recommendations": rec_data,
                    "unusual_expenses": anomaly_data["anomalies"][:5],
                },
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

        return Response(
            {
                "explanation": explanation,
                "recommendations": rec_data,
            }
        )
