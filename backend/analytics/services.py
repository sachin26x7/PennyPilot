from calendar import month_abbr, month_name
from datetime import date
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone

from accounts.models import UserProfile
from budgets.models import CategoryBudget, MonthlyBudget
from expenses.models import Expense, ExpenseCategory, Income, PaymentMethod

ZERO = Decimal("0.00")


def shift_month(year, month, offset):
    month_index = year * 12 + month - 1 + offset
    return month_index // 12, month_index % 12 + 1


def next_month_start(year, month):
    next_year, next_month = shift_month(year, month, 1)
    return date(next_year, next_month, 1)


def money(value):
    return format(value or ZERO, ".2f")


def percentage(numerator, denominator):
    if not denominator:
        return None
    return format(
        (numerator * Decimal("100") / denominator).quantize(Decimal("0.01")),
        ".2f",
    )


def total_expenses(user, start, end):
    return (
        Expense.objects.filter(
            user=user,
            expense_date__gte=start,
            expense_date__lt=end,
        ).aggregate(total=Sum("amount"))["total"]
        or ZERO
    )


def get_dashboard_data(user, year=None, month=None):
    today = timezone.localdate()
    year = year or today.year
    month = month or today.month
    current_start = date(year, month, 1)
    current_end = next_month_start(year, month)
    previous_year, previous_month = shift_month(year, month, -1)
    previous_start = date(previous_year, previous_month, 1)

    expenses = Expense.objects.filter(
        user=user,
        expense_date__gte=current_start,
        expense_date__lt=current_end,
    )
    current_total = (
        expenses.aggregate(total=Sum("amount"))["total"] or ZERO
    )
    previous_total = total_expenses(user, previous_start, current_start)
    monthly_budget = MonthlyBudget.objects.filter(
        user=user,
        year=year,
        month=month,
    ).first()
    profile_income = UserProfile.objects.filter(user=user).values_list(
        "monthly_income", flat=True
    ).first()
    recorded_income = (
        Income.objects.filter(
            user=user,
            income_date__gte=current_start,
            income_date__lt=current_end,
        ).aggregate(total=Sum("amount"))["total"]
    )
    effective_income = recorded_income if recorded_income is not None else profile_income

    category_budgets = {}
    if monthly_budget:
        category_budgets = dict(
            CategoryBudget.objects.filter(monthly_budget=monthly_budget).values_list(
                "category", "amount"
            )
        )

    category_rows = expenses.values("category").annotate(total=Sum("amount")).order_by(
        "-total", "category"
    )
    categories = [
        {
            "category": row["category"],
            "label": ExpenseCategory(row["category"]).label,
            "amount": money(row["total"]),
            "budget_amount": (
                money(category_budgets[row["category"]])
                if row["category"] in category_budgets
                else None
            ),
            "share_percent": percentage(row["total"], current_total),
        }
        for row in category_rows
    ]

    trend_start_year, trend_start_month = shift_month(year, month, -5)
    trend_start = date(trend_start_year, trend_start_month, 1)
    trend_rows = (
        Expense.objects.filter(
            user=user,
            expense_date__gte=trend_start,
            expense_date__lt=current_end,
        )
        .values("expense_date__year", "expense_date__month")
        .annotate(total=Sum("amount"))
    )
    trend_totals = {
        (row["expense_date__year"], row["expense_date__month"]): row["total"]
        for row in trend_rows
    }
    trend = []
    for offset in range(6):
        trend_year, trend_month = shift_month(trend_start_year, trend_start_month, offset)
        trend.append(
            {
                "year": trend_year,
                "month": trend_month,
                "label": month_name[trend_month],
                "amount": money(trend_totals.get((trend_year, trend_month), ZERO)),
            }
        )

    change = current_total - previous_total
    recent = expenses.order_by("-expense_date", "-id")[:5]
    return {
        "period": {
            "year": year,
            "month": month,
            "label": month_name[month],
        },
        "monthly_expenses": money(current_total),
        "monthly_budget": money(monthly_budget.amount) if monthly_budget else None,
        "remaining_budget": (
            money(monthly_budget.amount - current_total) if monthly_budget else None
        ),
        "spending_percent": (
            percentage(current_total, monthly_budget.amount) if monthly_budget else None
        ),
        "monthly_income": money(effective_income) if effective_income is not None else None,
        "savings_amount": (
            money(effective_income - current_total) if effective_income is not None else None
        ),
        "previous_month": {
            "year": previous_year,
            "month": previous_month,
            "label": month_name[previous_month],
            "total": money(previous_total),
            "change_amount": money(change),
            "change_percent": percentage(change, previous_total),
        },
        "category_spending": categories,
        "monthly_trend": trend,
        "recent_transactions": list(recent.values(
            "id",
            "title",
            "amount",
            "category",
            "expense_date",
            "payment_method",
            "merchant_name",
        )),
    }


def get_yearly_analytics(user, year=None):
    today = timezone.localdate()
    year = year or today.year
    previous_year = year - 1

    year_expenses = Expense.objects.filter(user=user, expense_date__year=year)
    prev_expenses = Expense.objects.filter(user=user, expense_date__year=previous_year)

    total_expenses_val = year_expenses.aggregate(total=Sum("amount"))["total"] or ZERO
    prev_total_val = prev_expenses.aggregate(total=Sum("amount"))["total"] or ZERO
    transaction_count = year_expenses.count()

    month_rows = (
        year_expenses.values("expense_date__month")
        .annotate(total=Sum("amount"))
    )
    month_totals = {row["expense_date__month"]: row["total"] or ZERO for row in month_rows}

    prev_month_rows = (
        prev_expenses.values("expense_date__month")
        .annotate(total=Sum("amount"))
    )
    prev_month_totals = {
        row["expense_date__month"]: row["total"] or ZERO for row in prev_month_rows
    }

    year_budgets = dict(
        MonthlyBudget.objects.filter(user=user, year=year).values_list("month", "amount")
    )

    monthly_comparison = []
    non_zero_months = []
    for m in range(1, 13):
        amt = month_totals.get(m, ZERO)
        prev_amt = prev_month_totals.get(m, ZERO)
        budget_amt = year_budgets.get(m)
        if amt > ZERO:
            non_zero_months.append((m, amt))
        monthly_comparison.append(
            {
                "month": m,
                "label": month_name[m],
                "short_label": month_abbr[m],
                "amount": money(amt),
                "previous_year_amount": money(prev_amt),
                "budget_amount": money(budget_amt) if budget_amt is not None else None,
            }
        )

    active_months = len(non_zero_months)
    avg_monthly = (
        (total_expenses_val / Decimal(active_months)).quantize(Decimal("0.01"))
        if active_months
        else ZERO
    )

    highest_month = None
    lowest_month = None
    if non_zero_months:
        high_m, high_amt = max(non_zero_months, key=lambda item: item[1])
        low_m, low_amt = min(non_zero_months, key=lambda item: item[1])
        highest_month = {
            "month": high_m,
            "label": month_name[high_m],
            "amount": money(high_amt),
        }
        lowest_month = {
            "month": low_m,
            "label": month_name[low_m],
            "amount": money(low_amt),
        }

    category_rows = (
        year_expenses.values("category")
        .annotate(total=Sum("amount"), count=Count("id"))
        .order_by("-total", "category")
    )
    category_totals = [
        {
            "category": row["category"],
            "label": ExpenseCategory(row["category"]).label,
            "amount": money(row["total"]),
            "share_percent": percentage(row["total"], total_expenses_val),
            "transaction_count": row["count"],
        }
        for row in category_rows
    ]

    payment_rows = (
        year_expenses.values("payment_method")
        .annotate(total=Sum("amount"), count=Count("id"))
        .order_by("-total", "payment_method")
    )
    payment_methods = [
        {
            "payment_method": row["payment_method"],
            "label": PaymentMethod(row["payment_method"]).label,
            "amount": money(row["total"]),
            "share_percent": percentage(row["total"], total_expenses_val),
            "transaction_count": row["count"],
        }
        for row in payment_rows
    ]

    recorded_annual_income = Income.objects.filter(
        user=user, income_date__year=year
    ).aggregate(total=Sum("amount"))["total"]

    change_amount = total_expenses_val - prev_total_val
    return {
        "year": year,
        "previous_year": previous_year,
        "total_expenses": money(total_expenses_val),
        "previous_year_total": money(prev_total_val),
        "change_amount": money(change_amount),
        "change_percent": percentage(change_amount, prev_total_val),
        "total_income": money(recorded_annual_income) if recorded_annual_income is not None else None,
        "net_savings": (
            money(recorded_annual_income - total_expenses_val)
            if recorded_annual_income is not None
            else None
        ),
        "average_monthly_spending": money(avg_monthly),
        "active_months": active_months,
        "transaction_count": transaction_count,
        "highest_month": highest_month,
        "lowest_month": lowest_month,
        "monthly_comparison": monthly_comparison,
        "category_totals": category_totals,
        "payment_methods": payment_methods,
    }
