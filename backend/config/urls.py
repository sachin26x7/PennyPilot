from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from accounts.views import (
    EmailVerificationView,
    LoginView,
    LogoutView,
    MeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RegisterView,
    ResendEmailVerificationView,
)
from ai_insights.views import (
    AIChatView,
    AIStatusView,
    ChatSessionDetailView,
    ChatSessionListCreateView,
)
from analytics.views import (
    AnomaliesView,
    AnomalyDismissView,
    AnomalyRestoreView,
    DashboardView,
    ExpenseForecastView,
    FinancialScenarioViewSet,
    RecommendationsExplainView,
    RecommendationsView,
    SimulateExplainView,
    SimulateFinancialView,
    YearlyAnalyticsView,
)
from budgets.views import (
    BudgetAlertsView,
    CategoryBudgetDetailView,
    CategoryBudgetListCreateView,
    MonthlyBudgetViewSet,
    SavingsGoalViewSet,
)
from expenses.views import (
    CategoryListView,
    ExpenseViewSet,
    IncomeViewSet,
    ReceiptOCRView,
    SuggestCategoryView,
)
from reports.views import (
    ExportExpensesCSVView,
    ExportMonthlyPDFView,
    HealthScoreView,
    MonthlyReportAISummaryView,
    MonthlyReportView,
    RecurringExpensesView,
)


router = DefaultRouter()
router.register("expenses", ExpenseViewSet, basename="expense")
router.register("incomes", IncomeViewSet, basename="income")
router.register("budgets", MonthlyBudgetViewSet, basename="budget")
router.register("goals", SavingsGoalViewSet, basename="goal")
router.register("scenarios", FinancialScenarioViewSet, basename="scenario")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/register/", RegisterView.as_view(), name="auth-register"),
    path("api/auth/verify-email/", EmailVerificationView.as_view(), name="auth-verify-email"),
    path(
        "api/auth/resend-verification/",
        ResendEmailVerificationView.as_view(),
        name="auth-resend-verification",
    ),
    path("api/auth/login/", LoginView.as_view(), name="auth-login"),
    path("api/auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("api/auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("api/auth/me/", MeView.as_view(), name="auth-me"),
    path(
        "api/auth/password-reset/",
        PasswordResetRequestView.as_view(),
        name="auth-password-reset",
    ),
    path(
        "api/auth/password-reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="auth-password-reset-confirm",
    ),
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="api-schema"), name="api-redoc"),
    path("api/categories/", CategoryListView.as_view(), name="category-list"),
    path(
        "api/expenses/suggest-category/",
        SuggestCategoryView.as_view(),
        name="expense-suggest-category",
    ),
    path(
        "api/expenses/ocr-receipt/",
        ReceiptOCRView.as_view(),
        name="expense-ocr-receipt",
    ),
    path(
        "api/reports/health-score/",
        HealthScoreView.as_view(),
        name="reports-health-score",
    ),
    path(
        "api/reports/recurring/",
        RecurringExpensesView.as_view(),
        name="reports-recurring",
    ),
    path(
        "api/reports/monthly/",
        MonthlyReportView.as_view(),
        name="reports-monthly",
    ),
    path(
        "api/reports/monthly/ai-summary/",
        MonthlyReportAISummaryView.as_view(),
        name="reports-monthly-ai-summary",
    ),
    path(
        "api/reports/export/csv/",
        ExportExpensesCSVView.as_view(),
        name="reports-export-csv",
    ),
    path(
        "api/reports/export/pdf/",
        ExportMonthlyPDFView.as_view(),
        name="reports-export-pdf",
    ),
    path(
        "api/analytics/dashboard/",
        DashboardView.as_view(),
        name="analytics-dashboard",
    ),
    path(
        "api/analytics/yearly/",
        YearlyAnalyticsView.as_view(),
        name="analytics-yearly",
    ),
    path(
        "api/analytics/forecast/",
        ExpenseForecastView.as_view(),
        name="analytics-forecast",
    ),
    path(
        "api/analytics/simulate/",
        SimulateFinancialView.as_view(),
        name="analytics-simulate",
    ),
    path(
        "api/analytics/simulate/explain/",
        SimulateExplainView.as_view(),
        name="analytics-simulate-explain",
    ),
    path(
        "api/analytics/anomalies/",
        AnomaliesView.as_view(),
        name="analytics-anomalies",
    ),
    path(
        "api/analytics/anomalies/dismiss/",
        AnomalyDismissView.as_view(),
        name="analytics-anomaly-dismiss",
    ),
    path(
        "api/analytics/anomalies/restore/",
        AnomalyRestoreView.as_view(),
        name="analytics-anomaly-restore",
    ),
    path(
        "api/analytics/recommendations/",
        RecommendationsView.as_view(),
        name="analytics-recommendations",
    ),
    path(
        "api/analytics/recommendations/explain/",
        RecommendationsExplainView.as_view(),
        name="analytics-recommendations-explain",
    ),
    path("api/ai/status/", AIStatusView.as_view(), name="ai-status"),
    path("api/ai/chat/", AIChatView.as_view(), name="ai-chat"),
    path("api/ai/sessions/", ChatSessionListCreateView.as_view(), name="ai-session-list"),
    path(
        "api/ai/sessions/<int:pk>/",
        ChatSessionDetailView.as_view(),
        name="ai-session-detail",
    ),
    path("api/budgets/alerts/", BudgetAlertsView.as_view(), name="budget-alerts"),
    path(
        "api/budgets/<int:monthly_budget_id>/categories/",
        CategoryBudgetListCreateView.as_view(),
        name="category-budget-list",
    ),
    path(
        "api/budgets/<int:monthly_budget_id>/categories/<int:category_budget_id>/",
        CategoryBudgetDetailView.as_view(),
        name="category-budget-detail",
    ),
    path("api/", include(router.urls)),
]
