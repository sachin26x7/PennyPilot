import math
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Sum
from django.utils import timezone

from accounts.models import UserProfile
from budgets.models import CategoryBudget, MonthlyBudget, SavingsGoal
from expenses.models import Expense, ExpenseCategory, Income

from .services import shift_month

ZERO = Decimal("0.00")
HUNDRED = Decimal("100")


def _q(value):
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _fmt(value):
    return format(_q(value), ".2f")


def simulate_financial_scenario(
    user,
    monthly_income=None,
    goal_amount=None,
    current_saved=None,
    savings_goal_id=None,
    category_adjustments=None,
    year=None,
    month=None,
):
    today = timezone.localdate()
    year = year or today.year
    month = month or today.month
    cur_start = date(year, month, 1)
    next_y, next_m = shift_month(year, month, 1)
    cur_end = date(next_y, next_m, 1)

    adjustments = category_adjustments or {}

    # 1. Determine baseline category spending (selected month, or trailing 3m average if empty)
    cur_rows = list(
        Expense.objects.filter(
            user=user, expense_date__gte=cur_start, expense_date__lt=cur_end
        )
        .values("category")
        .annotate(total=Sum("amount"))
    )

    if cur_rows:
        baseline_source = "selected_month"
        baseline_by_cat = {row["category"]: row["total"] or ZERO for row in cur_rows}
    else:
        t_start_y, t_start_m = shift_month(year, month, -3)
        t_start = date(t_start_y, t_start_m, 1)
        trail_rows = list(
            Expense.objects.filter(
                user=user, expense_date__gte=t_start, expense_date__lt=cur_start
            )
            .values("category")
            .annotate(total=Sum("amount"))
        )
        if trail_rows:
            baseline_source = "trailing_3m_average"
            baseline_by_cat = {
                row["category"]: _q((row["total"] or ZERO) / Decimal("3"))
                for row in trail_rows
            }
        else:
            baseline_source = "empty"
            baseline_by_cat = {}

    # 2. Retrieve current budgets
    monthly_budget_obj = MonthlyBudget.objects.filter(
        user=user, year=year, month=month
    ).first()
    current_total_budget = monthly_budget_obj.amount if monthly_budget_obj else None
    cat_budget_map = {}
    if monthly_budget_obj:
        cat_budget_map = dict(
            CategoryBudget.objects.filter(monthly_budget=monthly_budget_obj).values_list(
                "category", "amount"
            )
        )

    # 3. Effective monthly income
    if monthly_income is not None:
        effective_income = _q(monthly_income)
        income_source = "override"
    else:
        recorded_income = (
            Income.objects.filter(
                user=user, income_date__gte=cur_start, income_date__lt=cur_end
            ).aggregate(total=Sum("amount"))["total"]
        )
        if recorded_income is not None:
            effective_income = _q(recorded_income)
            income_source = "recorded_income"
        else:
            profile_income = (
                UserProfile.objects.filter(user=user)
                .values_list("monthly_income", flat=True)
                .first()
            )
            if profile_income is not None:
                effective_income = _q(profile_income)
                income_source = "profile"
            else:
                effective_income = None
                income_source = None

    # 4. Resolve savings goal if provided
    goal_obj = None
    if savings_goal_id is not None:
        goal_obj = SavingsGoal.objects.filter(user=user, pk=savings_goal_id).first()

    target_goal = None
    saved_so_far = _q(current_saved) if current_saved is not None else ZERO
    if goal_obj is not None:
        target_goal = goal_obj.target_amount
        if current_saved is None:
            saved_so_far = goal_obj.current_saved
    elif goal_amount is not None:
        target_goal = _q(goal_amount)

    # 5. Simulate category-by-category adjustments
    categories_breakdown = []
    baseline_total_spending = ZERO
    proposed_total_spending = ZERO
    proposed_cat_budget_sum = ZERO
    has_any_budget = current_total_budget is not None

    for cat_key, cat_label in ExpenseCategory.choices:
        base_spend = _q(baseline_by_cat.get(cat_key, ZERO))
        cur_budget = cat_budget_map.get(cat_key)
        adj = adjustments.get(cat_key) or {}

        raw_pct = adj.get("reduction_percent")
        pct = Decimal(str(raw_pct)) if raw_pct not in (None, "") else ZERO
        if pct < ZERO:
            pct = ZERO
        if pct > HUNDRED:
            pct = HUNDRED

        raw_prop_budget = adj.get("proposed_budget")
        prop_budget = (
            _q(Decimal(str(raw_prop_budget)))
            if raw_prop_budget not in (None, "")
            else None
        )

        if pct > ZERO:
            prop_spend = _q(base_spend * (HUNDRED - pct) / HUNDRED)
        elif prop_budget is not None and prop_budget < base_spend:
            prop_spend = prop_budget
        else:
            prop_spend = base_spend

        effective_prop_budget = (
            prop_budget
            if prop_budget is not None
            else (cur_budget if cur_budget is not None else (prop_spend if pct > ZERO else None))
        )
        if effective_prop_budget is not None:
            proposed_cat_budget_sum += effective_prop_budget
            has_any_budget = True

        savings_gain = _q(base_spend - prop_spend)
        baseline_total_spending += base_spend
        proposed_total_spending += prop_spend

        categories_breakdown.append(
            {
                "category": cat_key,
                "label": cat_label,
                "baseline_spending": _fmt(base_spend),
                "proposed_spending": _fmt(prop_spend),
                "monthly_savings_gain": _fmt(savings_gain),
                "reduction_percent": float(pct),
                "current_budget": _fmt(cur_budget) if cur_budget is not None else None,
                "proposed_budget": (
                    _fmt(effective_prop_budget)
                    if effective_prop_budget is not None
                    else None
                ),
            }
        )

    categories_breakdown.sort(
        key=lambda item: Decimal(item["baseline_spending"]),
        reverse=True,
    )

    expense_reduction_savings = _q(baseline_total_spending - proposed_total_spending)

    if effective_income is not None:
        baseline_monthly_savings = _q(effective_income - baseline_total_spending)
        proposed_monthly_savings = _q(effective_income - proposed_total_spending)
        effective_goal_rate = proposed_monthly_savings
        baseline_goal_rate = baseline_monthly_savings
    else:
        baseline_monthly_savings = None
        proposed_monthly_savings = None
        effective_goal_rate = expense_reduction_savings
        baseline_goal_rate = ZERO

    # 6. Goal timeline calculations
    remaining_goal = None
    baseline_months_to_goal = None
    proposed_months_to_goal = None
    months_saved = None

    if target_goal is not None:
        remaining_goal = max(ZERO, _q(target_goal - saved_so_far))
        if remaining_goal == ZERO:
            baseline_months_to_goal = 0
            proposed_months_to_goal = 0
            months_saved = 0
        else:
            if baseline_goal_rate > ZERO:
                baseline_months_to_goal = int(math.ceil(remaining_goal / baseline_goal_rate))
            if effective_goal_rate > ZERO:
                proposed_months_to_goal = int(math.ceil(remaining_goal / effective_goal_rate))
            if baseline_months_to_goal is not None and proposed_months_to_goal is not None:
                months_saved = baseline_months_to_goal - proposed_months_to_goal

    # 7. Cumulative projection curve (12 months or up to goal horizon capped at 24)
    horizon = 12
    if proposed_months_to_goal is not None and proposed_months_to_goal > 0:
        horizon = min(24, max(12, proposed_months_to_goal))

    projection_curve = []
    base_rate = baseline_goal_rate if baseline_goal_rate > ZERO else ZERO
    prop_rate = effective_goal_rate if effective_goal_rate > ZERO else ZERO
    for m_idx in range(horizon + 1):
        projection_curve.append(
            {
                "month_index": m_idx,
                "label": "Now" if m_idx == 0 else f"M{m_idx}",
                "baseline_cumulative": float(_q(saved_so_far + base_rate * m_idx)),
                "proposed_cumulative": float(_q(saved_so_far + prop_rate * m_idx)),
                "goal_target": float(target_goal) if target_goal is not None else None,
            }
        )

    return {
        "period": {"year": year, "month": month},
        "baseline_source": baseline_source,
        "income": {
            "monthly_income": _fmt(effective_income) if effective_income is not None else None,
            "source": income_source,
        },
        "summary": {
            "baseline_total_spending": _fmt(baseline_total_spending),
            "proposed_total_spending": _fmt(proposed_total_spending),
            "expense_reduction_savings": _fmt(expense_reduction_savings),
            "current_total_budget": (
                _fmt(current_total_budget) if current_total_budget is not None else None
            ),
            "proposed_total_budget": (
                _fmt(proposed_cat_budget_sum)
                if has_any_budget and proposed_cat_budget_sum > ZERO
                else (_fmt(proposed_total_spending) if expense_reduction_savings > ZERO else None)
            ),
            "baseline_monthly_savings": (
                _fmt(baseline_monthly_savings)
                if baseline_monthly_savings is not None
                else None
            ),
            "proposed_monthly_savings": (
                _fmt(proposed_monthly_savings)
                if proposed_monthly_savings is not None
                else None
            ),
        },
        "goal_projection": {
            "goal_id": goal_obj.id if goal_obj else None,
            "goal_title": goal_obj.title if goal_obj else None,
            "target_amount": _fmt(target_goal) if target_goal is not None else None,
            "current_saved": _fmt(saved_so_far),
            "remaining_amount": _fmt(remaining_goal) if remaining_goal is not None else None,
            "baseline_months_to_goal": baseline_months_to_goal,
            "proposed_months_to_goal": proposed_months_to_goal,
            "months_saved": months_saved,
        },
        "categories": categories_breakdown,
        "projection_curve": projection_curve,
    }
