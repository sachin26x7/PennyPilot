from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from django.db.models import Sum
from django.utils import timezone

from accounts.models import UserProfile
from budgets.models import CategoryBudget, MonthlyBudget, SavingsGoal
from expenses.models import Expense, ExpenseCategory, Income

from .services import money, next_month_start, percentage, shift_month

ZERO = Decimal("0.00")
DISCRETIONARY_CATEGORIES = {
    ExpenseCategory.FOOD,
    ExpenseCategory.SHOPPING,
    ExpenseCategory.ENTERTAINMENT,
    ExpenseCategory.TRAVEL,
    ExpenseCategory.PERSONAL_CARE,
}


def _q(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _ceil_months(remaining, monthly_savings):
    if remaining <= ZERO:
        return 0
    if monthly_savings <= ZERO:
        return None
    return int((remaining / monthly_savings).to_integral_value(rounding=ROUND_CEILING))


def generate_saving_recommendations(user, year=None, month=None, reference_date=None):
    """Compute actionable, Python-verified personalized saving recommendations."""
    today = reference_date or timezone.localdate()
    year = year or today.year
    month = month or today.month

    cur_start = date(year, month, 1)
    cur_end = next_month_start(year, month)
    prior_start_y, prior_start_m = shift_month(year, month, -3)
    prior_start = date(prior_start_y, prior_start_m, 1)

    cur_expenses = list(
        Expense.objects.filter(
            user=user,
            expense_date__gte=cur_start,
            expense_date__lt=cur_end,
        )
    )
    prior_expenses = list(
        Expense.objects.filter(
            user=user,
            expense_date__gte=prior_start,
            expense_date__lt=cur_start,
        )
    )

    cur_total = sum((e.amount for e in cur_expenses), ZERO)
    cur_by_cat = defaultdict(Decimal)
    micro_by_cat = defaultdict(lambda: [0, ZERO])
    for exp in cur_expenses:
        cur_by_cat[exp.category] += exp.amount
        if exp.category in DISCRETIONARY_CATEGORIES and exp.amount <= Decimal("500.00"):
            micro_by_cat[exp.category][0] += 1
            micro_by_cat[exp.category][1] += exp.amount

    prior_months_seen = defaultdict(set)
    prior_by_cat = defaultdict(Decimal)
    for exp in prior_expenses:
        ym = (exp.expense_date.year, exp.expense_date.month)
        prior_by_cat[exp.category] += exp.amount
        prior_months_seen[exp.category].add(ym)

    prior_cat_avg = {
        cat: _q(total / Decimal(len(prior_months_seen[cat])))
        for cat, total in prior_by_cat.items()
        if prior_months_seen[cat]
    }

    recorded_income = (
        Income.objects.filter(
            user=user, income_date__gte=cur_start, income_date__lt=cur_end
        ).aggregate(total=Sum("amount"))["total"]
    )
    profile_income = UserProfile.objects.filter(user=user).values_list(
        "monthly_income", flat=True
    ).first()
    effective_income = recorded_income if recorded_income is not None else profile_income

    monthly_budget = MonthlyBudget.objects.filter(
        user=user, year=year, month=month
    ).first()
    category_budgets = {}
    if monthly_budget:
        category_budgets = dict(
            CategoryBudget.objects.filter(monthly_budget=monthly_budget).values_list(
                "category", "amount"
            )
        )

    days_in_month = monthrange(year, month)[1]
    is_current_calendar_month = (year == today.year and month == today.month)
    days_elapsed = min(today.day, days_in_month) if is_current_calendar_month else days_in_month

    recommendations = []
    # Keep track of maximum suggested saving per category so headline total never double-counts
    category_saving_cap = defaultdict(Decimal)

    # 1. Budget overruns & near-limit pacing recommendations
    for cat_key, budget_amt in category_budgets.items():
        spent = cur_by_cat.get(cat_key, ZERO)
        if budget_amt <= ZERO:
            continue
        util_pct = (spent * Decimal("100")) / budget_amt
        cat_label = ExpenseCategory(cat_key).label
        if spent > budget_amt:
            overrun = _q(spent - budget_amt)
            target_cut_pct = min(40, max(10, int(((overrun * Decimal("100")) / spent).quantize(Decimal("1")))))
            recommendations.append(
                {
                    "id": f"budget-over-{cat_key}",
                    "kind": "budget_overrun",
                    "priority": "high",
                    "category": cat_key,
                    "category_label": cat_label,
                    "title": f"Reign in {cat_label} overrun",
                    "description": (
                        f"You have spent ₹{money(spent)} against a ₹{money(budget_amt)} budget "
                        f"({util_pct:.1f}% used). Trimming ₹{money(overrun)} next cycle restores budget balance."
                    ),
                    "potential_monthly_savings": money(overrun),
                    "annual_impact": money(_q(overrun * Decimal("12"))),
                    "simulator_preset": {
                        "category_adjustments": {
                            cat_key: {"reduction_percent": target_cut_pct}
                        }
                    },
                }
            )
            category_saving_cap[cat_key] = max(category_saving_cap[cat_key], overrun)
        elif is_current_calendar_month and util_pct >= Decimal("80.0") and days_elapsed < days_in_month:
            remaining_days = max(1, days_in_month - days_elapsed)
            left = _q(budget_amt - spent)
            daily_cap = _q(left / Decimal(remaining_days))
            projected_total = _q((spent / Decimal(max(1, days_elapsed))) * Decimal(days_in_month))
            projected_overrun = max(ZERO, _q(projected_total - budget_amt))
            if projected_overrun >= Decimal("100.00"):
                recommendations.append(
                    {
                        "id": f"budget-pace-{cat_key}",
                        "kind": "budget_pacing",
                        "priority": "high",
                        "category": cat_key,
                        "category_label": cat_label,
                        "title": f"Slow {cat_label} pace for remaining {remaining_days}d",
                        "description": (
                            f"{util_pct:.0f}% of your ₹{money(budget_amt)} {cat_label} budget is used with "
                            f"{remaining_days} days left. Keep spend within ₹{money(daily_cap)}/day to avoid a projected "
                            f"₹{money(projected_overrun)} overrun."
                        ),
                        "potential_monthly_savings": money(projected_overrun),
                        "annual_impact": money(_q(projected_overrun * Decimal("12"))),
                        "simulator_preset": {
                            "category_adjustments": {
                                cat_key: {"reduction_percent": 15}
                            }
                        },
                    }
                )
                category_saving_cap[cat_key] = max(category_saving_cap[cat_key], projected_overrun)

    # 2. Discretionary spend trim on highest discretionary category
    disc_candidates = []
    for cat_key in DISCRETIONARY_CATEGORIES:
        base_amt = max(cur_by_cat.get(cat_key, ZERO), prior_cat_avg.get(cat_key, ZERO))
        if base_amt >= Decimal("500.00"):
            disc_candidates.append((base_amt, cat_key))
    disc_candidates.sort(reverse=True)

    for base_amt, cat_key in disc_candidates[:2]:
        share = (base_amt * Decimal("100") / cur_total) if cur_total > ZERO else ZERO
        cut_pct = 20 if share >= Decimal("25.0") else 15
        savings = _q(base_amt * Decimal(cut_pct) / Decimal("100"))
        cat_label = ExpenseCategory(cat_key).label
        recommendations.append(
            {
                "id": f"disc-trim-{cat_key}",
                "kind": "discretionary_trim",
                "priority": "medium" if cut_pct == 15 else "high",
                "category": cat_key,
                "category_label": cat_label,
                "title": f"Trim {cat_label} by {cut_pct}%",
                "description": (
                    f"{cat_label} averages/totals ₹{money(base_amt)} per month. Reducing non-essential "
                    f"outlays here by {cut_pct}% unlocks ₹{money(savings)}/month without cutting core essentials."
                ),
                "potential_monthly_savings": money(savings),
                "annual_impact": money(_q(savings * Decimal("12"))),
                "simulator_preset": {
                    "category_adjustments": {
                        cat_key: {"reduction_percent": cut_pct}
                    }
                },
            }
        )
        category_saving_cap[cat_key] = max(category_saving_cap[cat_key], savings)

    # 3. Frequent small impulse purchases (micro-spend rollup)
    for cat_key, (cnt, total_micro) in sorted(
        micro_by_cat.items(), key=lambda x: x[1][1], reverse=True
    ):
        if cnt >= 5 and total_micro >= Decimal("800.00"):
            savings = _q(total_micro * Decimal("0.25"))
            cat_label = ExpenseCategory(cat_key).label
            recommendations.append(
                {
                    "id": f"micro-spend-{cat_key}",
                    "kind": "micro_spend",
                    "priority": "medium",
                    "category": cat_key,
                    "category_label": cat_label,
                    "title": f"Consolidate small {cat_label} orders",
                    "description": (
                        f"{cnt} small entries under ₹500 in {cat_label} added up to ₹{money(total_micro)} "
                        f"this month. Skipping 1 in 4 impulse purchases saves ₹{money(savings)}/month."
                    ),
                    "potential_monthly_savings": money(savings),
                    "annual_impact": money(_q(savings * Decimal("12"))),
                    "simulator_preset": {
                        "category_adjustments": {
                            cat_key: {"reduction_percent": 15}
                        }
                    },
                }
            )
            category_saving_cap[cat_key] = max(category_saving_cap[cat_key], savings)
            break

    # 4. Month-over-trailing-average creep check
    for cat_key, cur_amt in cur_by_cat.items():
        if cat_key == ExpenseCategory.HOUSING:
            continue
        avg_amt = prior_cat_avg.get(cat_key)
        if not avg_amt or avg_amt <= ZERO:
            continue
        creep = _q(cur_amt - avg_amt)
        pct_rise = (creep * Decimal("100")) / avg_amt
        if pct_rise >= Decimal("25.0") and creep >= Decimal("300.00"):
            suggested_rollback = _q(creep * Decimal("0.50"))
            cat_label = ExpenseCategory(cat_key).label
            pct_trim = min(35, max(10, int(((suggested_rollback * Decimal("100")) / cur_amt).quantize(Decimal("1")))))
            recommendations.append(
                {
                    "id": f"creep-{cat_key}",
                    "kind": "trend_creep",
                    "priority": "medium",
                    "category": cat_key,
                    "category_label": cat_label,
                    "title": f"Reverse {cat_label} spending creep",
                    "description": (
                        f"{cat_label} is ₹{money(cur_amt)} this month, up {pct_rise:.0f}% over your 3-month "
                        f"average of ₹{money(avg_amt)}. Pulling back half the increase saves ₹{money(suggested_rollback)}/month."
                    ),
                    "potential_monthly_savings": money(suggested_rollback),
                    "annual_impact": money(_q(suggested_rollback * Decimal("12"))),
                    "simulator_preset": {
                        "category_adjustments": {
                            cat_key: {"reduction_percent": pct_trim}
                        }
                    },
                }
            )
            category_saving_cap[cat_key] = max(category_saving_cap[cat_key], suggested_rollback)

    # Deduplicate same category keeping highest impact recommendation first, cap total list at 6
    priority_rank = {"high": 0, "medium": 1, "low": 2}
    recommendations.sort(
        key=lambda r: (
            priority_rank.get(r["priority"], 9),
            -Decimal(r["potential_monthly_savings"]),
        )
    )
    recommendations = recommendations[:6]

    combined_monthly_savings = _q(sum(category_saving_cap.values(), ZERO))
    combined_preset = {}
    for rec in recommendations:
        preset_map = rec.get("simulator_preset", {}).get("category_adjustments", {})
        for c_key, cfg in preset_map.items():
            if c_key not in combined_preset:
                combined_preset[c_key] = cfg

    # Savings rate & active savings goal acceleration
    current_savings = (
        _q(effective_income - cur_total) if effective_income is not None else None
    )
    savings_rate = (
        percentage(current_savings, effective_income)
        if effective_income and current_savings is not None
        else None
    )

    active_goal = None
    goal_obj = SavingsGoal.objects.filter(user=user).order_by("-updated_at", "-id").first()
    if goal_obj and goal_obj.target_amount > goal_obj.current_saved:
        remaining = _q(goal_obj.target_amount - goal_obj.current_saved)
        base_monthly = max(ZERO, current_savings) if current_savings is not None else ZERO
        boosted_monthly = _q(base_monthly + combined_monthly_savings)
        baseline_months = _ceil_months(remaining, base_monthly)
        boosted_months = _ceil_months(remaining, boosted_monthly)
        months_saved = (
            baseline_months - boosted_months
            if baseline_months is not None and boosted_months is not None
            else None
        )
        active_goal = {
            "id": goal_obj.id,
            "title": goal_obj.title,
            "remaining_amount": money(remaining),
            "baseline_months": baseline_months,
            "accelerated_months": boosted_months,
            "months_saved": months_saved,
        }

    return {
        "period": {"year": year, "month": month},
        "summary": {
            "effective_income": money(effective_income) if effective_income is not None else None,
            "current_expenses": money(cur_total),
            "current_savings": money(current_savings) if current_savings is not None else None,
            "current_savings_rate_percent": savings_rate,
            "potential_monthly_savings": money(combined_monthly_savings),
            "potential_annual_savings": money(_q(combined_monthly_savings * Decimal("12"))),
            "recommendation_count": len(recommendations),
        },
        "active_goal": active_goal,
        "combined_simulator_preset": combined_preset,
        "recommendations": recommendations,
    }
