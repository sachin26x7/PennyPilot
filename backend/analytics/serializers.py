import math
from decimal import Decimal, InvalidOperation

from rest_framework import serializers

from budgets.models import FinancialScenario
from expenses.models import ExpenseCategory

from .simulator import simulate_financial_scenario

MAX_FINANCIAL_AMOUNT = Decimal("9999999999.99")


class DashboardQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=1900, max_value=9998, required=False)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)


class YearlyQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=1900, max_value=9998, required=False)


class ForecastQuerySerializer(serializers.Serializer):
    as_of = serializers.DateField(required=False)


class AnomalyQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=1900, max_value=9998, required=False)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)
    include_dismissed = serializers.BooleanField(required=False, default=False)
    as_of = serializers.DateField(required=False)


class AnomalyDismissSerializer(serializers.Serializer):
    anomaly_key = serializers.CharField(max_length=120, trim_whitespace=True)
    reason = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )


class AnomalyRestoreSerializer(serializers.Serializer):
    anomaly_key = serializers.CharField(max_length=120, trim_whitespace=True)


class RecommendationQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=1900, max_value=9998, required=False)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)
    as_of = serializers.DateField(required=False)


def _validate_adjustments(value):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise serializers.ValidationError("category_adjustments must be an object.")
    valid_categories = set(ExpenseCategory.values)
    cleaned = {}
    for cat_key, cfg in value.items():
        if cat_key not in valid_categories:
            raise serializers.ValidationError(f"Unknown category '{cat_key}'.")
        if not isinstance(cfg, dict):
            raise serializers.ValidationError(f"Adjustment for '{cat_key}' must be an object.")
        item = {}
        if "reduction_percent" in cfg and cfg["reduction_percent"] not in (None, ""):
            raw_pct = cfg["reduction_percent"]
            if isinstance(raw_pct, bool):
                raise serializers.ValidationError(
                    f"Invalid reduction_percent for '{cat_key}'."
                )
            try:
                pct = float(raw_pct)
            except (TypeError, ValueError) as exc:
                raise serializers.ValidationError(
                    f"Invalid reduction_percent for '{cat_key}'."
                ) from exc
            if not math.isfinite(pct) or pct < 0 or pct > 100:
                raise serializers.ValidationError(
                    f"reduction_percent for '{cat_key}' must be between 0 and 100."
                )
            item["reduction_percent"] = pct
        if "proposed_budget" in cfg and cfg["proposed_budget"] not in (None, ""):
            raw_budget = cfg["proposed_budget"]
            if isinstance(raw_budget, bool):
                raise serializers.ValidationError(
                    f"Invalid proposed_budget for '{cat_key}'."
                )
            try:
                budget = Decimal(str(raw_budget))
            except (InvalidOperation, ValueError, TypeError) as exc:
                raise serializers.ValidationError(
                    f"Invalid proposed_budget for '{cat_key}'."
                ) from exc
            if (
                not budget.is_finite()
                or budget < 0
                or budget > MAX_FINANCIAL_AMOUNT
            ):
                raise serializers.ValidationError(
                    f"proposed_budget for '{cat_key}' must be between 0 and {MAX_FINANCIAL_AMOUNT}."
                )
            item["proposed_budget"] = str(budget)
        cleaned[cat_key] = item
    return cleaned


class SimulateInputSerializer(serializers.Serializer):
    monthly_income = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.00"), required=False, allow_null=True
    )
    goal_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01"), required=False, allow_null=True
    )
    current_saved = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.00"), required=False, allow_null=True
    )
    savings_goal_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    category_adjustments = serializers.JSONField(required=False, default=dict)
    year = serializers.IntegerField(min_value=1900, max_value=9998, required=False)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)

    def validate_category_adjustments(self, value):
        return _validate_adjustments(value)


class FinancialScenarioSerializer(serializers.ModelSerializer):
    simulation = serializers.SerializerMethodField()

    class Meta:
        model = FinancialScenario
        fields = (
            "id",
            "name",
            "monthly_income",
            "savings_goal",
            "goal_amount",
            "category_adjustments",
            "notes",
            "simulation",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_category_adjustments(self, value):
        return _validate_adjustments(value)

    def validate_savings_goal(self, value):
        if value is not None:
            request = self.context.get("request")
            if request and value.user_id != request.user.id:
                raise serializers.ValidationError("Selected savings goal does not exist.")
        return value

    def get_simulation(self, obj) -> dict:
        return simulate_financial_scenario(
            obj.user,
            monthly_income=obj.monthly_income,
            goal_amount=obj.goal_amount,
            savings_goal_id=obj.savings_goal_id,
            category_adjustments=obj.category_adjustments,
        )
