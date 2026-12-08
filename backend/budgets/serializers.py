from rest_framework import serializers

from .models import CategoryBudget, MonthlyBudget, SavingsGoal
from .services import ZERO, budget_spending_key, budget_summary


class CategoryBudgetSerializer(serializers.ModelSerializer):
    summary = serializers.SerializerMethodField()

    class Meta:
        model = CategoryBudget
        fields = ("id", "category", "amount", "summary", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_category(self, value):
        monthly_budget = self.context.get("monthly_budget")
        if monthly_budget is None:
            return value
        category_budgets = CategoryBudget.objects.filter(
            monthly_budget=monthly_budget,
            category=value,
        )
        if self.instance:
            category_budgets = category_budgets.exclude(pk=self.instance.pk)
        if category_budgets.exists():
            raise serializers.ValidationError(
                "A budget already exists for this category and month."
            )
        return value

    def get_summary(self, obj):
        spending = self.context.get("spending", {})
        spent = spending.get(budget_spending_key(obj), ZERO)
        return budget_summary(obj.amount, spent)


class BudgetPeriodQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=1900, max_value=9999, required=False)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)


class SavingsGoalSerializer(serializers.ModelSerializer):
    progress_percent = serializers.SerializerMethodField()
    remaining_amount = serializers.SerializerMethodField()

    class Meta:
        model = SavingsGoal
        fields = (
            "id",
            "title",
            "target_amount",
            "current_saved",
            "goal_type",
            "target_date",
            "progress_percent",
            "remaining_amount",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_progress_percent(self, obj) -> str:
        if not obj.target_amount:
            return "0.00"
        pct = min(100.0, float(obj.current_saved) * 100.0 / float(obj.target_amount))
        return f"{pct:.2f}"

    def get_remaining_amount(self, obj) -> str:
        rem = max(ZERO, obj.target_amount - obj.current_saved)
        return format(rem, ".2f")


class MonthlyBudgetSerializer(serializers.ModelSerializer):
    category_budgets = CategoryBudgetSerializer(many=True, read_only=True)
    summary = serializers.SerializerMethodField()

    class Meta:
        model = MonthlyBudget
        fields = (
            "id",
            "year",
            "month",
            "amount",
            "summary",
            "category_budgets",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        user = self.instance.user if self.instance else self.context["request"].user
        year = attrs.get("year", self.instance.year if self.instance else None)
        month = attrs.get("month", self.instance.month if self.instance else None)
        existing = MonthlyBudget.objects.filter(user=user, year=year, month=month)
        if self.instance:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise serializers.ValidationError(
                {"month": "A monthly budget already exists for this period."}
            )
        return attrs

    def get_summary(self, obj):
        spending = self.context.get("spending", {})
        spent = spending.get(budget_spending_key(obj), ZERO)
        return budget_summary(obj.amount, spent)


class BudgetPeriodQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=1900, max_value=9999, required=False)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)


class SavingsGoalSerializer(serializers.ModelSerializer):
    progress_percent = serializers.SerializerMethodField()
    remaining_amount = serializers.SerializerMethodField()

    class Meta:
        model = SavingsGoal
        fields = (
            "id",
            "title",
            "target_amount",
            "current_saved",
            "goal_type",
            "target_date",
            "progress_percent",
            "remaining_amount",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_progress_percent(self, obj) -> str:
        if not obj.target_amount:
            return "0.00"
        pct = min(100.0, float(obj.current_saved) * 100.0 / float(obj.target_amount))
        return f"{pct:.2f}"

    def get_remaining_amount(self, obj) -> str:
        rem = max(ZERO, obj.target_amount - obj.current_saved)
        return format(rem, ".2f")
