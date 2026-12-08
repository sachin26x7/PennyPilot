from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

import numpy as np
from django.utils import timezone
from sklearn.ensemble import IsolationForest

from expenses.models import Expense, ExpenseCategory

from .models import AnomalyDismissal
from .services import money, next_month_start, shift_month

ZERO = Decimal("0.00")
MINIMUM_TRANSACTIONS_RECOMMENDED = 5
MIN_FLAG_FLOOR = 100.0


def _quantize(value):
    return Decimal(str(float(value))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _baseline_stats(amounts):
    arr = np.asarray(amounts, dtype=float)
    median = float(np.median(arr))
    mean = float(np.mean(arr))
    mad = float(np.median(np.abs(arr - median)))
    q1, q3 = np.percentile(arr, [25, 75])
    iqr = float(q3 - q1)
    std = float(np.std(arr))
    return {
        "count": len(arr),
        "median": median,
        "mean": mean,
        "mad": mad,
        "iqr": iqr,
        "iqr_upper": float(q3 + 1.5 * iqr),
        "std": std,
    }


def _modified_z(value, stats):
    mad = stats["mad"]
    median = stats["median"]
    if mad > 1e-6:
        return 0.6745 * (value - median) / mad
    std = stats["std"]
    if std > 1e-6:
        return (value - stats["mean"]) / std
    if median > 0 and value > median:
        return (value / median) * 2.0
    return 0.0


def _build_feature_matrix(expenses_list, cat_stats, global_stats):
    rows = []
    for exp in expenses_list:
        amt = float(exp.amount)
        ref = cat_stats.get(exp.category) or global_stats
        med = max(ref["median"], 1.0)
        z = _modified_z(amt, ref)
        rows.append([float(np.log1p(amt)), amt / med, z])
    return np.asarray(rows, dtype=float)


def detect_anomalies(user, year=None, month=None, include_dismissed=False, reference_date=None):
    """Detect unusual expenses, category spikes, frequency surges, and duplicates."""
    today = reference_date or timezone.localdate()
    year = year or today.year
    month = month or today.month

    target_start = date(year, month, 1)
    target_end = next_month_start(year, month)
    hist_year, hist_month = shift_month(year, month, -12)
    history_start = date(hist_year, hist_month, 1)

    expenses = list(
        Expense.objects.filter(
            user=user,
            expense_date__gte=history_start,
            expense_date__lt=target_end,
        ).order_by("expense_date", "id")
    )

    target_expenses = [
        exp for exp in expenses if target_start <= exp.expense_date < target_end
    ]
    prior_expenses = [exp for exp in expenses if exp.expense_date < target_start]

    dismissals = {
        row.anomaly_key: row
        for row in AnomalyDismissal.objects.filter(user=user)
    }

    anomalies = []

    if len(expenses) >= MINIMUM_TRANSACTIONS_RECOMMENDED and target_expenses:
        ref_pool = prior_expenses if len(prior_expenses) >= MINIMUM_TRANSACTIONS_RECOMMENDED else expenses
        global_stats = _baseline_stats([float(e.amount) for e in ref_pool])

        cat_groups = defaultdict(list)
        for exp in ref_pool:
            cat_groups[exp.category].append(float(exp.amount))
        cat_stats = {
            cat: _baseline_stats(vals)
            for cat, vals in cat_groups.items()
            if len(vals) >= 4
        }

        iso_flags = {}
        if len(expenses) >= 12:
            X_all = _build_feature_matrix(expenses, cat_stats, global_stats)
            iso = IsolationForest(contamination=0.1, random_state=42)
            iso.fit(X_all)
            X_target = _build_feature_matrix(target_expenses, cat_stats, global_stats)
            preds = iso.predict(X_target)
            scores = iso.decision_function(X_target)
            for idx, exp in enumerate(target_expenses):
                iso_flags[exp.id] = (int(preds[idx]) == -1, float(scores[idx]))

        # 1. Transaction-level statistical & ML outlier detection
        for exp in target_expenses:
            amt = float(exp.amount)
            uses_cat = exp.category in cat_stats
            stats = cat_stats[exp.category] if uses_cat else global_stats
            baseline_label = (
                f"{ExpenseCategory(exp.category).label} baseline"
                if uses_cat
                else "overall spending baseline"
            )

            # Exclude tiny baselines when comparing within the current period only
            if ref_pool is expenses and stats["count"] <= 2:
                continue

            median = stats["median"]
            floor_amount = max(MIN_FLAG_FLOOR, median * 1.6)
            if amt < floor_amount:
                continue

            z_score = _modified_z(amt, stats)
            multiplier = (amt / median) if median > 0 else 1.0
            above_iqr = stats["iqr"] > 0 and amt > stats["iqr_upper"]
            flat_spike = stats["mad"] == 0 and multiplier >= 2.2
            iso_outlier, _ = iso_flags.get(exp.id, (False, 0.0))

            statistical_hit = (z_score >= 2.5 and (above_iqr or flat_spike or multiplier >= 2.0))
            ml_combined_hit = iso_outlier and multiplier >= 2.2

            if not (statistical_hit or ml_combined_hit):
                continue

            severity = "high" if (z_score >= 4.0 or multiplier >= 3.0) else "medium"
            cat_display = ExpenseCategory(exp.category).label
            explanation = (
                f"₹{money(exp.amount)} in {cat_display} is {multiplier:.1f}x your typical "
                f"{baseline_label} median of ₹{money(_quantize(median))} "
                f"(modified z-score {z_score:.1f})."
            )
            if iso_outlier:
                explanation += " Also flagged as a multivariate outlier by Isolation Forest."

            anomalies.append(
                {
                    "anomaly_key": f"tx:{exp.id}",
                    "type": "transaction_outlier",
                    "type_label": "Unusual Transaction",
                    "severity": severity,
                    "title": exp.title,
                    "merchant_name": exp.merchant_name,
                    "category": exp.category,
                    "category_label": cat_display,
                    "expense_id": exp.id,
                    "expense_date": exp.expense_date.isoformat(),
                    "amount": money(exp.amount),
                    "baseline_median": money(_quantize(median)),
                    "baseline_mean": money(_quantize(stats["mean"])),
                    "multiplier": round(multiplier, 2),
                    "z_score": round(z_score, 2),
                    "detection_method": (
                        "MAD + IQR + IsolationForest"
                        if iso_outlier
                        else "MAD + IQR statistical baseline"
                    ),
                    "explanation": explanation,
                }
            )

    # 2. Category monthly spike & frequency surge detection
    prior_cat_months = defaultdict(lambda: defaultdict(lambda: [0.0, 0]))
    for exp in prior_expenses:
        ym = (exp.expense_date.year, exp.expense_date.month)
        prior_cat_months[exp.category][ym][0] += float(exp.amount)
        prior_cat_months[exp.category][ym][1] += 1

    target_cat_totals = defaultdict(float)
    target_cat_counts = defaultdict(int)
    for exp in target_expenses:
        target_cat_totals[exp.category] += float(exp.amount)
        target_cat_counts[exp.category] += 1

    for cat_key, cur_total in target_cat_totals.items():
        month_map = prior_cat_months.get(cat_key)
        if not month_map or len(month_map) < 2:
            continue
        hist_totals = [v[0] for v in month_map.values()]
        hist_counts = [v[1] for v in month_map.values()]
        avg_total = float(np.mean(hist_totals))
        med_total = float(np.median(hist_totals))
        excess = cur_total - avg_total

        if avg_total > 0 and cur_total >= avg_total * 1.5 and cur_total >= med_total * 1.45 and excess >= 200.0:
            pct_inc = ((cur_total - avg_total) / avg_total) * 100.0
            cat_display = ExpenseCategory(cat_key).label
            severity = "high" if pct_inc >= 100.0 or excess >= 2000.0 else "medium"
            anomalies.append(
                {
                    "anomaly_key": f"cat:{cat_key}:{year}-{month:02d}",
                    "type": "category_spike",
                    "type_label": "Category Spend Spike",
                    "severity": severity,
                    "title": f"{cat_display} monthly spike",
                    "merchant_name": "",
                    "category": cat_key,
                    "category_label": cat_display,
                    "expense_id": None,
                    "expense_date": target_start.isoformat(),
                    "amount": money(_quantize(cur_total)),
                    "baseline_median": money(_quantize(med_total)),
                    "baseline_mean": money(_quantize(avg_total)),
                    "multiplier": round(cur_total / avg_total, 2),
                    "z_score": None,
                    "detection_method": f"Trailing {len(hist_totals)}-month category benchmark",
                    "explanation": (
                        f"{cat_display} spending reached ₹{money(_quantize(cur_total))} this month — "
                        f"{pct_inc:.0f}% above your ₹{money(_quantize(avg_total))} trailing monthly average "
                        f"(+₹{money(_quantize(excess))})."
                    ),
                }
            )

        avg_count = float(np.mean(hist_counts))
        cur_count = target_cat_counts[cat_key]
        if cur_count >= 5 and avg_count > 0 and cur_count >= avg_count * 2.0 and (cur_count - avg_count) >= 3:
            cat_display = ExpenseCategory(cat_key).label
            anomalies.append(
                {
                    "anomaly_key": f"freq:{cat_key}:{year}-{month:02d}",
                    "type": "frequency_surge",
                    "type_label": "Frequency Surge",
                    "severity": "medium",
                    "title": f"Frequent {cat_display} entries",
                    "merchant_name": "",
                    "category": cat_key,
                    "category_label": cat_display,
                    "expense_id": None,
                    "expense_date": target_start.isoformat(),
                    "amount": money(_quantize(cur_total)),
                    "baseline_median": money(_quantize(med_total)),
                    "baseline_mean": money(_quantize(avg_total)),
                    "multiplier": round(cur_count / avg_count, 2),
                    "z_score": None,
                    "detection_method": "Transaction cadence monitor",
                    "explanation": (
                        f"Logged {cur_count} transactions in {cat_display} this month vs your "
                        f"average of {avg_count:.1f} per active month (total ₹{money(_quantize(cur_total))})."
                    ),
                }
            )

    # 3. Potential duplicate transaction detection within the target month
    dup_buckets = defaultdict(list)
    for exp in target_expenses:
        label_key = (exp.merchant_name or exp.title).strip().lower()
        if label_key:
            dup_buckets[(exp.category, exp.amount, label_key)].append(exp)

    for (cat_key, amt, _), group in dup_buckets.items():
        if len(group) < 2:
            continue
        for idx in range(1, len(group)):
            prev_exp = group[idx - 1]
            cur_exp = group[idx]
            day_gap = abs((cur_exp.expense_date - prev_exp.expense_date).days)
            if day_gap <= 1:
                cat_display = ExpenseCategory(cat_key).label
                anomalies.append(
                    {
                        "anomaly_key": f"dup:{cur_exp.id}",
                        "type": "potential_duplicate",
                        "type_label": "Potential Duplicate",
                        "severity": "medium",
                        "title": cur_exp.title,
                        "merchant_name": cur_exp.merchant_name,
                        "category": cat_key,
                        "category_label": cat_display,
                        "expense_id": cur_exp.id,
                        "expense_date": cur_exp.expense_date.isoformat(),
                        "amount": money(amt),
                        "baseline_median": money(amt),
                        "baseline_mean": money(amt),
                        "multiplier": 1.0,
                        "z_score": None,
                        "detection_method": "Exact amount + merchant/title window check",
                        "explanation": (
                            f"Repeated ₹{money(amt)} charge for '{cur_exp.title}' within "
                            f"{day_gap} day(s) of entry on {prev_exp.expense_date.isoformat()}."
                        ),
                    }
                )

    severity_rank = {"high": 0, "medium": 1, "low": 2}
    enriched = []
    for item in anomalies:
        dismiss_record = dismissals.get(item["anomaly_key"])
        item["dismissed"] = dismiss_record is not None
        item["dismissed_reason"] = dismiss_record.reason if dismiss_record else ""
        item["dismissed_at"] = (
            dismiss_record.dismissed_at.isoformat() if dismiss_record else None
        )
        enriched.append(item)

    enriched.sort(
        key=lambda x: (
            x["dismissed"],
            severity_rank.get(x["severity"], 9),
            -float(x["amount"]),
            x["anomaly_key"],
        )
    )

    active = [item for item in enriched if not item["dismissed"]]
    dismissed_list = [item for item in enriched if item["dismissed"]]
    visible = enriched if include_dismissed else active

    flagged_total = sum((Decimal(item["amount"]) for item in active), ZERO)
    high_count = sum(1 for item in active if item["severity"] == "high")

    return {
        "period": {"year": year, "month": month},
        "has_sufficient_data": len(expenses) >= MINIMUM_TRANSACTIONS_RECOMMENDED,
        "minimum_transactions_recommended": MINIMUM_TRANSACTIONS_RECOMMENDED,
        "analyzed_transaction_count": len(target_expenses),
        "history_transaction_count": len(expenses),
        "summary": {
            "active_count": len(active),
            "high_severity_count": high_count,
            "dismissed_count": len(dismissed_list),
            "total_flagged_amount": money(flagged_total),
        },
        "anomalies": visible,
        "dismissed_anomalies": dismissed_list if include_dismissed else [],
    }
