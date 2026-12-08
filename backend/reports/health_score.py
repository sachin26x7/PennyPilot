from calendar import monthrange
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Sum
from django.utils import timezone

from accounts.models import UserProfile
from analytics.anomaly_detector import detect_anomalies
from analytics.services import get_dashboard_data, money, next_month_start, shift_month
from budgets.models import CategoryBudget, MonthlyBudget, SavingsGoal
from budgets.services import get_budget_alerts
from expenses.models import Expense, Income

ZERO = Decimal("0.00")


def _q(val):
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def compute_financial_health_score(user, year=None, month=None, reference_date=None):
    """Calculate an objective 0-100 Financial Health Score from user financial data."""
    today = reference_date or timezone.localdate()
    year = year or today.year
    month = month or today.month

    dashboard = get_dashboard_data(user, year=year, month=month)
    anomalies = detect_anomalies(user, year=year, month=month, reference_date=today)
    alerts = get_budget_alerts(user, year=year, month=month)

    expenses_dec = Decimal(dashboard["monthly_expenses"])
    income_str = dashboard.get("monthly_income")
    income_dec = Decimal(income_str) if income_str is not None else None

    pillars = []

    # 1. Savings Rate Pillar (35 pts)
    if income_dec is not None and income_dec > ZERO:
        savings = income_dec - expenses_dec
        rate_pct = float((savings * Decimal("100")) / income_dec)
        if rate_pct >= 25.0:
            s_score = 35
        elif rate_pct <= 0.0:
            s_score = max(0, round(10 + rate_pct * 0.25))
        else:
            s_score = min(35, max(5, round((rate_pct / 25.0) * 35)))
        s_note = (
            f"Saving {rate_pct:.1f}% of effective ₹{money(income_dec)} monthly income "
            f"(₹{money(savings)} net)."
        )
    else:
        s_score = 12 if expenses_dec > ZERO else 18
        s_note = "Add recorded income or profile monthly income to calibrate your exact savings rate."
    pillars.append(
        {
            "key": "savings_rate",
            "label": "Savings Rate",
            "score": s_score,
            "max_score": 35,
            "percent": round((s_score / 35) * 100),
            "note": s_note,
        }
    )

    # 2. Budget Adherence Pillar (30 pts)
    monthly_budget = MonthlyBudget.objects.filter(user=user, year=year, month=month).first()
    if monthly_budget and monthly_budget.amount > ZERO:
        util_pct = float((expenses_dec * Decimal("100")) / monthly_budget.amount)
        over_cats = sum(1 for a in alerts["alerts"] if a.get("status") == "exceeded")
        if util_pct <= 85.0 and over_cats == 0:
            b_score = 30
        elif util_pct <= 100.0:
            b_score = max(14, 26 - over_cats * 4)
        else:
            overrun_pct = min(60.0, util_pct - 100.0)
            b_score = max(0, round(20 - (overrun_pct / 60.0) * 20 - over_cats * 2))
        b_note = f"{util_pct:.1f}% of ₹{money(monthly_budget.amount)} monthly budget used ({over_cats} category overruns)."
    else:
        b_score = 12
        b_note = "No monthly budget configured for this period yet."
    pillars.append(
        {
            "key": "budget_adherence",
            "label": "Budget Discipline",
            "score": b_score,
            "max_score": 30,
            "percent": round((b_score / 30) * 100),
            "note": b_note,
        }
    )

    # 3. Spending Stability & Anomaly Control (20 pts)
    active_anom = anomalies["summary"]["active_count"]
    high_anom = anomalies["summary"]["high_severity_count"]
    prev_pct = dashboard.get("previous_month", {}).get("change_percent")
    jump_penalty = 0
    if prev_pct is not None and float(prev_pct) > 35.0:
        jump_penalty = 4
    anom_penalty = min(14, high_anom * 5 + max(0, active_anom - high_anom) * 2)
    st_score = max(2, 20 - anom_penalty - jump_penalty)
    st_note = (
        f"{active_anom} active unusual alerts ({high_anom} high-severity) detected this period."
        if active_anom
        else "Spending pattern aligns smoothly with historical baselines."
    )
    pillars.append(
        {
            "key": "stability",
            "label": "Spending Stability",
            "score": st_score,
            "max_score": 20,
            "percent": round((st_score / 20) * 100),
            "note": st_note,
        }
    )

    # 4. Goal Momentum Pillar (15 pts)
    goals = list(SavingsGoal.objects.filter(user=user))
    if goals:
        avg_progress = sum(
            min(1.0, float(g.current_saved / g.target_amount))
            for g in goals
            if g.target_amount > ZERO
        ) / len(goals)
        # Active goal tracking earns base 6 pts + up to 9 pts for funding progress
        g_score = min(15, 6 + round(avg_progress * 9))
        g_note = f"Tracking {len(goals)} savings goal(s) with {avg_progress * 100:.0f}% average completion."
    else:
        g_score = 4
        g_note = "Create a savings goal in the Simulator to earn goal-tracking momentum points."
    pillars.append(
        {
            "key": "goals",
            "label": "Goal Momentum",
            "score": g_score,
            "max_score": 15,
            "percent": round((g_score / 15) * 100),
            "note": g_note,
        }
    )

    total_score = sum(p["score"] for p in pillars)
    if total_score >= 85:
        grade, status_label = "A", "Excellent"
    elif total_score >= 70:
        grade, status_label = "B+", "Healthy"
    elif total_score >= 55:
        grade, status_label = "B", "Steady"
    elif total_score >= 40:
        grade, status_label = "C", "Fair"
    else:
        grade, status_label = "D", "Needs Attention"

    weakest = min(pillars, key=lambda p: p["percent"])

    return {
        "period": {"year": year, "month": month},
        "score": total_score,
        "max_score": 100,
        "grade": grade,
        "status": status_label,
        "focus_area": weakest["label"],
        "focus_tip": weakest["note"],
        "pillars": pillars,
    }
