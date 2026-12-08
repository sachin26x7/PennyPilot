import calendar
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

import numpy as np
import pandas as pd
from django.utils import timezone
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from budgets.models import MonthlyBudget
from expenses.models import Expense, ExpenseCategory

from .services import shift_month

MINIMUM_MONTHS_FOR_ML = 3


def _fmt(value):
    quantized = Decimal(str(max(0.0, float(value)))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return format(quantized, ".2f")


def _fmt_signed(value):
    quantized = Decimal(str(float(value))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return format(quantized, ".2f")


def _month_series(df, start_ym, end_ym):
    """Build a contiguous monthly Series indexed by (year, month) from start_ym to end_ym."""
    periods = []
    cur_y, cur_m = start_ym
    while (cur_y, cur_m) <= end_ym:
        periods.append((cur_y, cur_m))
        cur_y, cur_m = shift_month(cur_y, cur_m, 1)

    grouped = df.groupby(["year", "month"])["amount"].sum()
    values = [float(grouped.get(ym, 0.0)) for ym in periods]
    return periods, np.array(values, dtype=float)


def _fit_ridge_forecast(periods, values):
    """Fit a scikit-learn Ridge pipeline on engineered temporal & lag features.

    Returns (prediction, lower_bound, upper_bound, mae, r2_like, slope_per_month).
    """
    n = len(values)
    t = np.arange(n, dtype=float)
    slope = float(np.polyfit(t, values, 1)[0]) if n >= 2 else 0.0

    # Constant or zero-variance history
    if np.allclose(values, values[0]):
        pred = max(0.0, float(values[-1]))
        margin = max(pred * 0.10, 0.0)
        return pred, max(0.0, pred - margin), pred + margin, 0.0, 1.0, 0.0

    use_seasonal = n >= 6
    rows = []
    targets = []
    for idx in range(1, n):
        lag_1 = values[idx - 1]
        window_start = max(0, idx - 3)
        rolling_3 = float(np.mean(values[window_start:idx]))
        month_num = periods[idx][1]
        feat = [float(idx), lag_1, rolling_3]
        if use_seasonal:
            angle = 2.0 * np.pi * month_num / 12.0
            feat.extend([float(np.sin(angle)), float(np.cos(angle))])
        rows.append(feat)
        targets.append(values[idx])

    X = np.array(rows, dtype=float)
    y = np.array(targets, dtype=float)

    alpha = 2.5 if n < 6 else 1.5
    model = Pipeline([
        ("scaler", StandardScaler()),
        ("ridge", Ridge(alpha=alpha)),
    ])
    model.fit(X, y)

    fitted = np.maximum(0.0, model.predict(X))
    residuals = y - fitted
    mae = float(np.mean(np.abs(residuals)))

    # Residual standard error adjusted for sample size & regularized degrees of freedom
    dof = max(1, len(y) - 2)
    rmse = float(np.sqrt(np.sum(residuals ** 2) / dof))
    # 80% normal quantile (~1.28) scaled with finite-sample cushion
    sample_cushion = 1.0 + (1.0 / max(2, len(y)))
    margin = max(rmse * 1.28 * sample_cushion, mae * 1.1)

    next_y, next_m = shift_month(periods[-1][0], periods[-1][1], 1)
    next_lag_1 = values[-1]
    next_rolling_3 = float(np.mean(values[max(0, n - 3):n]))
    next_feat = [float(n), next_lag_1, next_rolling_3]
    if use_seasonal:
        angle = 2.0 * np.pi * next_m / 12.0
        next_feat.extend([float(np.sin(angle)), float(np.cos(angle))])

    raw_pred = float(model.predict(np.array([next_feat], dtype=float))[0])
    # Blend very slightly only if model predicts wildly negative/extreme with tiny sample
    pred = max(0.0, raw_pred)
    lower = max(0.0, pred - margin)
    upper = max(pred, pred + margin)

    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2_like = 1.0 - (float(np.sum(residuals ** 2)) / ss_tot) if ss_tot > 1e-9 else 0.0
    return pred, lower, upper, mae, r2_like, slope


def _classify_trend(slope, mean_val):
    if mean_val <= 0:
        return "stable", 0.0
    pct_per_month = (slope / mean_val) * 100.0
    if pct_per_month >= 5.0:
        return "increasing", round(pct_per_month, 1)
    if pct_per_month <= -5.0:
        return "decreasing", round(pct_per_month, 1)
    return "stable", round(pct_per_month, 1)


def _compute_eom_estimate(df, ref_date, current_budget_amount):
    """Estimate current month's end-of-month expenditure with uncertainty bounds."""
    days_in_month = calendar.monthrange(ref_date.year, ref_date.month)[1]
    days_elapsed = ref_date.day
    days_remaining = max(0, days_in_month - days_elapsed)

    cur_mask = (df["year"] == ref_date.year) & (df["month"] == ref_date.month)
    cur_df = df[cur_mask]
    spent_so_far = float(cur_df["amount"].sum()) if not cur_df.empty else 0.0

    # Historical daily average from all days before current month (or including current month)
    prior_df = df[~cur_mask]
    if not prior_df.empty:
        prior_daily = prior_df.groupby("expense_date")["amount"].sum()
        # Account for zero-spend days across prior span
        min_d = prior_df["expense_date"].min()
        prev_month_end = date(ref_date.year, ref_date.month, 1)
        prior_span_days = max(1, (prev_month_end - min_d).days)
        prior_daily_mean = float(prior_df["amount"].sum()) / prior_span_days
        # Fill zeros for daily std calculation
        all_prior_days = np.zeros(prior_span_days, dtype=float)
        nonzero_vals = prior_daily.values.astype(float)
        k = min(len(nonzero_vals), prior_span_days)
        all_prior_days[:k] = nonzero_vals[:k]
        daily_std = float(np.std(all_prior_days))
    else:
        prior_daily_mean = spent_so_far / max(1, days_elapsed)
        daily_std = float(cur_df.groupby("expense_date")["amount"].sum().std() or 0.0) if len(cur_df) > 1 else prior_daily_mean * 0.5

    current_daily_rate = spent_so_far / max(1, days_elapsed)
    # Empirical shrinkage weight toward current month's pace as days progress
    weight = days_elapsed / float(days_in_month)
    blended_daily = weight * current_daily_rate + (1.0 - weight) * prior_daily_mean

    expected_eom = spent_so_far + (days_remaining * blended_daily)
    # Uncertainty scales with sqrt(days_remaining) * daily_std
    eom_margin = 1.28 * daily_std * float(np.sqrt(max(0, days_remaining)))
    if days_remaining > 0 and eom_margin == 0.0:
        eom_margin = expected_eom * 0.08 * (days_remaining / float(days_in_month))

    eom_lower = max(spent_so_far, expected_eom - eom_margin)
    eom_upper = max(expected_eom, expected_eom + eom_margin)

    projected_vs_budget = None
    if current_budget_amount and current_budget_amount > 0:
        projected_vs_budget = round((expected_eom / float(current_budget_amount)) * 100.0, 2)

    return {
        "spent_so_far": _fmt(spent_so_far),
        "expected": _fmt(expected_eom),
        "lower_bound": _fmt(eom_lower),
        "upper_bound": _fmt(eom_upper),
        "daily_average": _fmt(current_daily_rate),
        "days_elapsed": days_elapsed,
        "days_in_month": days_in_month,
        "days_remaining": days_remaining,
        "projected_vs_budget_percent": projected_vs_budget,
    }


def get_expense_forecast(user, reference_date=None):
    ref_date = reference_date or timezone.localdate()
    next_y, next_m = shift_month(ref_date.year, ref_date.month, 1)

    expenses_qs = Expense.objects.filter(
        user=user,
        expense_date__lte=ref_date,
    ).values("amount", "category", "expense_date")
    rows = list(expenses_qs)

    monthly_budget = MonthlyBudget.objects.filter(
        user=user, year=ref_date.year, month=ref_date.month
    ).first()
    budget_amount = float(monthly_budget.amount) if monthly_budget else None

    current_period_meta = {
        "year": ref_date.year,
        "month": ref_date.month,
        "label": calendar.month_name[ref_date.month],
    }
    target_period_meta = {
        "year": next_y,
        "month": next_m,
        "label": calendar.month_name[next_m],
    }

    if not rows:
        return {
            "data_status": "empty",
            "message": "Record expenses to unlock ML spending forecasts and trend analysis.",
            "history_months": 0,
            "minimum_months_required": MINIMUM_MONTHS_FOR_ML,
            "transaction_count": 0,
            "current_period": current_period_meta,
            "target_period": target_period_meta,
            "end_of_month_estimate": None,
            "next_month_forecast": None,
            "category_forecasts": [],
            "trends": {"increasing": [], "decreasing": [], "stable": []},
            "timeline": [],
            "factors": [],
        }

    df = pd.DataFrame(rows)
    df["amount"] = df["amount"].astype(float)
    df["expense_date"] = pd.to_datetime(df["expense_date"]).dt.date
    df["year"] = df["expense_date"].apply(lambda d: d.year)
    df["month"] = df["expense_date"].apply(lambda d: d.month)

    distinct_months = sorted({(int(y), int(m)) for y, m in zip(df["year"], df["month"])})
    start_ym = distinct_months[0]
    end_ym = (ref_date.year, ref_date.month)

    periods, monthly_totals = _month_series(df, start_ym, end_ym)
    history_months = len(distinct_months)
    eom_estimate = _compute_eom_estimate(df, ref_date, budget_amount)

    timeline = [
        {
            "year": y,
            "month": m,
            "label": f"{calendar.month_abbr[m]} {y}",
            "short_label": calendar.month_abbr[m],
            "actual_amount": _fmt(val),
            "predicted_amount": None,
            "lower_bound": None,
            "upper_bound": None,
            "is_forecast": False,
        }
        for (y, m), val in zip(periods, monthly_totals)
    ]

    if history_months < MINIMUM_MONTHS_FOR_ML:
        return {
            "data_status": "insufficient_history",
            "message": (
                f"Currently {history_months} of {MINIMUM_MONTHS_FOR_ML} required months of "
                "expense history are available. End-of-month pacing is shown; next-month "
                "ML regression unlocks once 3 distinct months are recorded."
            ),
            "history_months": history_months,
            "minimum_months_required": MINIMUM_MONTHS_FOR_ML,
            "transaction_count": len(df),
            "current_period": current_period_meta,
            "target_period": target_period_meta,
            "end_of_month_estimate": eom_estimate,
            "next_month_forecast": None,
            "category_forecasts": [],
            "trends": {"increasing": [], "decreasing": [], "stable": []},
            "timeline": timeline,
            "factors": [
                {
                    "title": "Insufficient multi-month history",
                    "detail": (
                        f"Add expenses across at least {MINIMUM_MONTHS_FOR_ML} distinct calendar "
                        "months so Ridge regression can learn baseline momentum and variance."
                    ),
                    "impact": "info",
                }
            ],
        }

    # For training next-month forecast, replace an incomplete current month's partial sum
    # with its EOM estimate if ref_date is mid-month and current month has fewer than full days,
    # while keeping timeline actual_amount honest.
    training_values = monthly_totals.copy()
    if eom_estimate["days_remaining"] > 0:
        training_values[-1] = float(eom_estimate["expected"])

    pred, lower, upper, mae, r2_like, overall_slope = _fit_ridge_forecast(
        periods, training_values
    )
    uncertainty_margin = (upper - lower) / 2.0
    cv = (uncertainty_margin / pred) if pred > 0 else 1.0

    if len(periods) >= 6 and cv <= 0.20:
        confidence_level = "high"
    elif cv <= 0.40:
        confidence_level = "moderate"
    else:
        confidence_level = "low"

    timeline.append(
        {
            "year": next_y,
            "month": next_m,
            "label": f"{calendar.month_abbr[next_m]} {next_y} (Forecast)",
            "short_label": f"{calendar.month_abbr[next_m]}*",
            "actual_amount": None,
            "predicted_amount": _fmt(pred),
            "lower_bound": _fmt(lower),
            "upper_bound": _fmt(upper),
            "is_forecast": True,
        }
    )

    # Category-wise forecasts & trends
    category_forecasts = []
    increasing_list = []
    decreasing_list = []
    stable_list = []

    for cat_key in sorted(df["category"].unique()):
        cat_df = df[df["category"] == cat_key]
        _, cat_vals = _month_series(cat_df, start_ym, end_ym)
        # Active average across all months in span
        cat_mean = float(np.mean(cat_vals))
        last_month_val = float(cat_vals[-1])
        cat_pred, cat_low, cat_high, _, _, cat_slope = _fit_ridge_forecast(periods, cat_vals)
        trend, trend_pct = _classify_trend(cat_slope, cat_mean)
        cat_label = ExpenseCategory(cat_key).label

        entry = {
            "category": cat_key,
            "label": cat_label,
            "last_month_amount": _fmt(last_month_val),
            "average_amount": _fmt(cat_mean),
            "predicted_amount": _fmt(cat_pred),
            "lower_bound": _fmt(cat_low),
            "upper_bound": _fmt(cat_high),
            "trend": trend,
            "trend_percent": trend_pct,
        }
        category_forecasts.append(entry)
        if trend == "increasing":
            increasing_list.append(cat_label)
        elif trend == "decreasing":
            decreasing_list.append(cat_label)
        else:
            stable_list.append(cat_label)

    category_forecasts.sort(key=lambda item: float(item["predicted_amount"]), reverse=True)

    # Explain influencing factors transparently
    factors = []
    overall_mean = float(np.mean(training_values))
    overall_trend, overall_trend_pct = _classify_trend(overall_slope, overall_mean)
    if overall_trend == "increasing":
        factors.append(
            {
                "title": "Upward monthly momentum",
                "detail": (
                    f"Spending has grown by roughly ₹{_fmt_signed(overall_slope)} per month "
                    f"({overall_trend_pct:+.1f}%/mo) over your {len(periods)}-month span."
                ),
                "impact": "up",
            }
        )
    elif overall_trend == "decreasing":
        factors.append(
            {
                "title": "Downward spending trend",
                "detail": (
                    f"Spending has eased by roughly ₹{_fmt_signed(abs(overall_slope))} per month "
                    f"({overall_trend_pct:.1f}%/mo) across recent months."
                ),
                "impact": "down",
            }
        )
    else:
        factors.append(
            {
                "title": "Steady baseline spending",
                "detail": (
                    f"Monthly spending stays relatively consistent around an average of "
                    f"₹{_fmt(overall_mean)}."
                ),
                "impact": "neutral",
            }
        )

    if category_forecasts:
        top_cat = category_forecasts[0]
        top_share = (
            round((float(top_cat["predicted_amount"]) / pred) * 100.0, 1)
            if pred > 0
            else 0.0
        )
        factors.append(
            {
                "title": f"Primary driver: {top_cat['label']}",
                "detail": (
                    f"{top_cat['label']} accounts for ~{top_share}% of next month's forecast "
                    f"(₹{top_cat['predicted_amount']}, trend: {top_cat['trend']})."
                ),
                "impact": "up" if top_cat["trend"] == "increasing" else "neutral",
            }
        )

    factors.append(
        {
            "title": f"Forecast uncertainty ({confidence_level} confidence)",
            "detail": (
                f"Historical volatility sets an 80% prediction band of ±₹{_fmt(uncertainty_margin)} "
                f"(₹{_fmt(lower)} – ₹{_fmt(upper)})."
            ),
            "impact": "neutral",
        }
    )

    if budget_amount is not None and budget_amount > 0:
        vs_budget = ((pred - budget_amount) / budget_amount) * 100.0
        factors.append(
            {
                "title": "Budget alignment",
                "detail": (
                    f"Next month's forecast (₹{_fmt(pred)}) sits "
                    f"{abs(vs_budget):.1f}% {'above' if vs_budget > 0 else 'below'} "
                    f"your current ₹{_fmt(budget_amount)} monthly budget."
                ),
                "impact": "up" if vs_budget > 0 else "down",
            }
        )

    return {
        "data_status": "ready",
        "message": None,
        "history_months": history_months,
        "minimum_months_required": MINIMUM_MONTHS_FOR_ML,
        "transaction_count": len(df),
        "current_period": current_period_meta,
        "target_period": target_period_meta,
        "end_of_month_estimate": eom_estimate,
        "next_month_forecast": {
            "expected": _fmt(pred),
            "lower_bound": _fmt(lower),
            "upper_bound": _fmt(upper),
            "uncertainty_margin": _fmt(uncertainty_margin),
            "confidence_level": confidence_level,
            "model_name": "Scikit-learn Ridge Regression (temporal + lag + seasonal features)"
            if len(periods) >= 6
            else "Scikit-learn Ridge Regression (temporal + lag features)",
            "mae": _fmt(mae),
            "r2_score": round(r2_like, 3),
        },
        "category_forecasts": category_forecasts,
        "trends": {
            "increasing": increasing_list,
            "decreasing": decreasing_list,
            "stable": stable_list,
        },
        "timeline": timeline,
        "factors": factors,
    }
