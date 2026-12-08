from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

import numpy as np
from django.utils import timezone

from analytics.services import money, shift_month
from expenses.models import Expense, ExpenseCategory

ZERO = Decimal("0.00")


def _q(val):
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _classify_cadence(avg_gap_days):
    if 5.0 <= avg_gap_days <= 9.0:
        return "weekly", "Weekly", Decimal("4.33"), 7
    if 12.0 <= avg_gap_days <= 17.0:
        return "biweekly", "Biweekly", Decimal("2.17"), 14
    if 24.0 <= avg_gap_days <= 36.0:
        return "monthly", "Monthly", Decimal("1.00"), 30
    if 80.0 <= avg_gap_days <= 105.0:
        return "quarterly", "Quarterly", Decimal("0.3333"), 90
    if 345.0 <= avg_gap_days <= 385.0:
        return "annual", "Annual", Decimal("0.0833"), 365
    return None, None, None, None


def detect_recurring_expenses(user, reference_date=None):
    """Identify recurring bills and subscriptions from historical user expenses."""
    today = reference_date or timezone.localdate()
    start_y, start_m = shift_month(today.year, today.month, -12)
    window_start = date(start_y, start_m, 1)

    expenses = list(
        Expense.objects.filter(
            user=user,
            expense_date__gte=window_start,
            expense_date__lte=today,
        ).order_by("expense_date", "id")
    )

    groups = defaultdict(list)
    for exp in expenses:
        raw_label = (exp.merchant_name or exp.title or "").strip().lower()
        # Normalize extra spaces / trailing punctuation
        norm_label = " ".join(raw_label.split())
        if not norm_label:
            continue
        groups[(norm_label, exp.category)].append(exp)

    recurring = []
    for (norm_label, cat_key), items in groups.items():
        # Collapse same-day entries so same-day duplicate does not masquerade as recurring
        by_date = {}
        for item in items:
            by_date[item.expense_date] = item
        ordered = [by_date[d] for d in sorted(by_date.keys())]
        if len(ordered) < 2:
            continue

        gaps = [
            (ordered[idx].expense_date - ordered[idx - 1].expense_date).days
            for idx in range(1, len(ordered))
        ]
        avg_gap = float(np.mean(gaps))
        cadence_code, cadence_label, monthly_mult, step_days = _classify_cadence(avg_gap)
        if not cadence_code:
            continue

        # Ensure gaps do not swing wildly if there are >= 3 intervals
        if len(gaps) >= 2 and float(np.std(gaps)) > max(8.0, avg_gap * 0.35):
            continue

        amounts = np.array([float(x.amount) for x in ordered], dtype=float)
        mean_amt = float(np.mean(amounts))
        if mean_amt <= 0:
            continue
        cv = float(np.std(amounts) / mean_amt)
        if cv > 0.18:
            continue

        latest = ordered[-1]
        est_amount = _q(Decimal(str(mean_amt)))
        monthly_cost = _q(est_amount * monthly_mult)
        annual_cost = _q(monthly_cost * Decimal("12"))
        next_due = latest.expense_date + timedelta(days=step_days)
        display_name = latest.merchant_name.strip() or latest.title.strip()

        confidence = "high" if (len(ordered) >= 3 and cv <= 0.05) else "medium"

        recurring.append(
            {
                "key": f"{cat_key}:{norm_label}",
                "name": display_name,
                "category": cat_key,
                "category_label": ExpenseCategory(cat_key).label,
                "cadence": cadence_code,
                "cadence_label": cadence_label,
                "average_interval_days": round(avg_gap, 1),
                "occurrence_count": len(ordered),
                "average_amount": money(est_amount),
                "estimated_monthly_cost": money(monthly_cost),
                "estimated_annual_cost": money(annual_cost),
                "last_paid_date": latest.expense_date.isoformat(),
                "next_expected_date": next_due.isoformat(),
                "payment_method": latest.payment_method,
                "confidence": confidence,
            }
        )

    recurring.sort(key=lambda r: (-float(r["estimated_monthly_cost"]), r["name"].lower()))

    total_monthly = sum((Decimal(r["estimated_monthly_cost"]) for r in recurring), ZERO)
    total_annual = sum((Decimal(r["estimated_annual_cost"]) for r in recurring), ZERO)

    return {
        "as_of_date": today.isoformat(),
        "recurring_count": len(recurring),
        "estimated_monthly_total": money(total_monthly),
        "estimated_annual_total": money(total_annual),
        "items": recurring,
    }
