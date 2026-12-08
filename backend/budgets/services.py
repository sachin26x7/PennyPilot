from decimal import Decimal

from django.db.models import Q, Sum
from django.utils import timezone

from expenses.models import Expense, ExpenseCategory

from .models import MonthlyBudget

ZERO = Decimal("0.00")


def get_spending_by_period(budgets):
    budgets = list(budgets)
    if not budgets:
        return {}

    user_id = budgets[0].user_id
    periods = {(budget.year, budget.month) for budget in budgets}
    period_filter = Q()
    for year, month in periods:
        period_filter |= Q(expense_date__year=year, expense_date__month=month)

    totals = {}
    rows = (
        Expense.objects.filter(user_id=user_id)
        .filter(period_filter)
        .values("expense_date__year", "expense_date__month", "category")
        .annotate(total=Sum("amount"))
    )
    for row in rows:
        year = row["expense_date__year"]
        month = row["expense_date__month"]
        amount = row["total"] or ZERO
        totals[(year, month, None)] = totals.get((year, month, None), ZERO) + amount
        totals[(year, month, row["category"])] = amount
    return totals


def budget_summary(amount, spent):
    utilization = (spent * Decimal("100") / amount).quantize(Decimal("0.01"))
    if spent >= amount:
        alert = "exceeded"
    elif spent * Decimal("100") >= amount * Decimal("80"):
        alert = "warning"
    else:
        alert = "on_track"
    return {
        "spent": format(spent, ".2f"),
        "remaining": format(amount - spent, ".2f"),
        "utilization_percent": format(utilization, ".2f"),
        "alert": alert,
    }


def budget_spending_key(budget, category=None):
    if isinstance(budget, MonthlyBudget):
        return (budget.year, budget.month, category)
    monthly_budget = budget.monthly_budget
    return (monthly_budget.year, monthly_budget.month, budget.category)


def get_budget_alerts(user, year=None, month=None):
    today = timezone.localdate()
    year = year or today.year
    month = month or today.month
    monthly_budget = (
        MonthlyBudget.objects.filter(user=user, year=year, month=month)
        .prefetch_related("category_budgets")
        .first()
    )
    if not monthly_budget:
        return {
            "year": year,
            "month": month,
            "alerts": [],
            "total_alerts": 0,
            "exceeded_count": 0,
            "warning_count": 0,
        }

    spending = get_spending_by_period([monthly_budget])
    alerts = []

    monthly_spent = spending.get(budget_spending_key(monthly_budget), ZERO)
    monthly_stat = budget_summary(monthly_budget.amount, monthly_spent)
    if monthly_stat["alert"] in {"warning", "exceeded"}:
        alerts.append(
            {
                "scope": "monthly",
                "category": None,
                "label": "Overall monthly budget",
                "budget_amount": format(monthly_budget.amount, ".2f"),
                **monthly_stat,
            }
        )

    for cat_budget in monthly_budget.category_budgets.all():
        cat_spent = spending.get(budget_spending_key(cat_budget), ZERO)
        cat_stat = budget_summary(cat_budget.amount, cat_spent)
        if cat_stat["alert"] in {"warning", "exceeded"}:
            alerts.append(
                {
                    "scope": "category",
                    "category": cat_budget.category,
                    "label": ExpenseCategory(cat_budget.category).label,
                    "budget_amount": format(cat_budget.amount, ".2f"),
                    **cat_stat,
                }
            )

    exceeded_count = sum(1 for item in alerts if item["alert"] == "exceeded")
    warning_count = sum(1 for item in alerts if item["alert"] == "warning")
    return {
        "year": year,
        "month": month,
        "alerts": alerts,
        "total_alerts": len(alerts),
        "exceeded_count": exceeded_count,
        "warning_count": warning_count,
    }
