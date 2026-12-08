import re
from datetime import date
from decimal import Decimal

from django.db.models import Q, Sum
from django.utils import timezone

from analytics.anomaly_detector import detect_anomalies
from analytics.ml_forecast import get_expense_forecast
from analytics.recommendations import generate_saving_recommendations
from analytics.services import get_dashboard_data, get_yearly_analytics, money, shift_month
from budgets.services import get_budget_alerts
from expenses.models import Expense, ExpenseCategory

ZERO = Decimal("0.00")
DISCRETIONARY_CATEGORIES = {
    ExpenseCategory.FOOD,
    ExpenseCategory.ENTERTAINMENT,
    ExpenseCategory.SHOPPING,
    ExpenseCategory.TRAVEL,
    ExpenseCategory.PERSONAL_CARE,
}
STOPWORDS = {
    "what", "where", "when", "which", "much", "many", "most", "this", "last",
    "next", "month", "year", "with", "from", "have", "spend", "spent", "money",
    "expenses", "expense", "compare", "biggest", "unnecessary", "save", "budget",
    "exceed", "likely", "about", "could", "would", "should", "there", "their",
    "total", "average", "show", "tell", "give", "please", "financial", "analysis",
}


def _extract_keywords(message_text):
    tokens = re.findall(r"[a-zA-Z0-9]{3,32}", (message_text or "").lower())
    return [tok for tok in dict.fromkeys(tokens) if tok not in STOPWORDS][:4]


def build_financial_context(user, message_text="", reference_date=None):
    """Retrieve strictly user-scoped, Python-calculated financial facts for LLM grounding."""
    today = reference_date or timezone.localdate()
    year, month = today.year, today.month
    prev_y, prev_m = shift_month(year, month, -1)

    dashboard = get_dashboard_data(user, year=year, month=month)
    alerts = get_budget_alerts(user, year=year, month=month)
    yearly = get_yearly_analytics(user, year=year)
    forecast = get_expense_forecast(user, reference_date=today)
    anomalies = detect_anomalies(user, year=year, month=month, reference_date=today)
    recommendations = generate_saving_recommendations(
        user, year=year, month=month, reference_date=today
    )

    cur_start = date(year, month, 1)
    next_y, next_m = shift_month(year, month, 1)
    cur_end = date(next_y, next_m, 1)
    prev_start = date(prev_y, prev_m, 1)

    cur_expenses = Expense.objects.filter(
        user=user, expense_date__gte=cur_start, expense_date__lt=cur_end
    )
    prev_expenses = Expense.objects.filter(
        user=user, expense_date__gte=prev_start, expense_date__lt=cur_start
    )

    cur_by_cat = {
        row["category"]: row["total"] or ZERO
        for row in cur_expenses.values("category").annotate(total=Sum("amount"))
    }
    prev_by_cat = {
        row["category"]: row["total"] or ZERO
        for row in prev_expenses.values("category").annotate(total=Sum("amount"))
    }
    budget_by_cat = {
        item["category"]: item["budget_amount"]
        for item in dashboard["category_spending"]
        if item["budget_amount"] is not None
    }

    all_cats = sorted(set(cur_by_cat.keys()) | set(prev_by_cat.keys()))
    category_comparisons = []
    for cat_key in all_cats:
        c_val = cur_by_cat.get(cat_key, ZERO)
        p_val = prev_by_cat.get(cat_key, ZERO)
        category_comparisons.append(
            {
                "category": cat_key,
                "label": ExpenseCategory(cat_key).label,
                "current_month": money(c_val),
                "previous_month": money(p_val),
                "change_amount": format(c_val - p_val, ".2f"),
                "budget_amount": budget_by_cat.get(cat_key),
            }
        )
    category_comparisons.sort(key=lambda item: Decimal(item["current_month"]), reverse=True)

    top_expenses = [
        {
            "title": exp.title,
            "amount": money(exp.amount),
            "category": ExpenseCategory(exp.category).label,
            "date": exp.expense_date.isoformat(),
            "merchant": exp.merchant_name or None,
        }
        for exp in cur_expenses.order_by("-amount", "-expense_date")[:8]
    ]

    discretionary_expenses = [
        {
            "title": exp.title,
            "amount": money(exp.amount),
            "category": ExpenseCategory(exp.category).label,
            "date": exp.expense_date.isoformat(),
            "merchant": exp.merchant_name or None,
        }
        for exp in cur_expenses.filter(category__in=DISCRETIONARY_CATEGORIES).order_by(
            "-amount", "-expense_date"
        )[:8]
    ]

    # Keyword-specific lookup for targeted user queries (e.g. merchant/item name)
    keyword_matches = []
    keywords = _extract_keywords(message_text)
    if keywords:
        kw_query = Q()
        for kw in keywords:
            kw_query |= Q(title__icontains=kw) | Q(merchant_name__icontains=kw) | Q(description__icontains=kw)
        matched_qs = Expense.objects.filter(user=user).filter(kw_query).order_by("-expense_date", "-id")
        matched_total = matched_qs.aggregate(total=Sum("amount"))["total"] or ZERO
        matched_rows = [
            {
                "title": exp.title,
                "amount": money(exp.amount),
                "category": ExpenseCategory(exp.category).label,
                "date": exp.expense_date.isoformat(),
                "merchant": exp.merchant_name or None,
            }
            for exp in matched_qs[:8]
        ]
        if matched_rows:
            keyword_matches = {
                "keywords": keywords,
                "total_matched_amount": money(matched_total),
                "matched_count": matched_qs.count(),
                "sample_transactions": matched_rows,
            }

    # Python-computed savings & budget exceedance projections
    projected_next_month_savings = None
    next_forecast = forecast.get("next_month_forecast")
    if next_forecast and dashboard.get("monthly_income") is not None:
        income_dec = Decimal(dashboard["monthly_income"])
        pred_dec = Decimal(next_forecast["expected"])
        projected_next_month_savings = format(income_dec - pred_dec, ".2f")

    eom = forecast.get("end_of_month_estimate")
    projected_budget_overrun = None
    if eom and dashboard.get("monthly_budget") is not None:
        budget_dec = Decimal(dashboard["monthly_budget"])
        eom_dec = Decimal(eom["expected"])
        projected_budget_overrun = {
            "monthly_budget": dashboard["monthly_budget"],
            "estimated_end_of_month": eom["expected"],
            "estimated_variance": format(eom_dec - budget_dec, ".2f"),
            "likely_to_exceed": eom_dec > budget_dec,
        }

    return {
        "currency": "INR",
        "as_of_date": today.isoformat(),
        "current_month_summary": {
            "period": dashboard["period"],
            "monthly_expenses": dashboard["monthly_expenses"],
            "monthly_budget": dashboard["monthly_budget"],
            "remaining_budget": dashboard["remaining_budget"],
            "spending_percent": dashboard["spending_percent"],
            "monthly_income": dashboard["monthly_income"],
            "savings_so_far": dashboard["savings_amount"],
            "previous_month": dashboard["previous_month"],
            "six_month_trend": dashboard["monthly_trend"],
        },
        "budget_alerts": alerts["alerts"],
        "category_comparisons": category_comparisons,
        "top_expenses_this_month": top_expenses,
        "discretionary_expenses_this_month": discretionary_expenses,
        "yearly_summary": {
            "year": yearly["year"],
            "total_expenses": yearly["total_expenses"],
            "previous_year_total": yearly["previous_year_total"],
            "change_percent": yearly["change_percent"],
            "average_monthly_spending": yearly["average_monthly_spending"],
        },
        "ml_forecast": {
            "data_status": forecast["data_status"],
            "history_months": forecast["history_months"],
            "end_of_month_estimate": eom,
            "next_month_forecast": next_forecast,
            "projected_next_month_savings": projected_next_month_savings,
            "projected_budget_overrun": projected_budget_overrun,
            "trends": forecast["trends"],
        },
        "unusual_expenses": {
            "summary": anomalies["summary"],
            "active_alerts": anomalies["anomalies"][:5],
        },
        "saving_recommendations": {
            "summary": recommendations["summary"],
            "active_goal": recommendations["active_goal"],
            "top_recommendations": recommendations["recommendations"][:5],
        },
        "keyword_matches": keyword_matches or None,
    }
