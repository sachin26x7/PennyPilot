from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from expenses.models import ExpenseCategory


class MonthlyBudget(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="monthly_budgets",
    )
    year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1900), MaxValueValidator(9999)]
    )
    month = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "-month"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "year", "month"],
                name="monthly_budget_user_period_uniq",
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="monthly_budget_amount_positive",
            ),
            models.CheckConstraint(
                condition=Q(month__gte=1) & Q(month__lte=12),
                name="monthly_budget_month_valid",
            ),
        ]

    def __str__(self):
        return f"{self.user_id}: {self.year}-{self.month:02d}"


class CategoryBudget(models.Model):
    monthly_budget = models.ForeignKey(
        MonthlyBudget,
        on_delete=models.CASCADE,
        related_name="category_budgets",
    )
    category = models.CharField(max_length=32, choices=ExpenseCategory.choices)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category"]
        constraints = [
            models.UniqueConstraint(
                fields=["monthly_budget", "category"],
                name="category_budget_period_cat_uniq",
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="category_budget_amount_positive",
            ),
            models.CheckConstraint(
                condition=Q(category__in=ExpenseCategory.values),
                name="category_budget_category_valid",
            ),
        ]

    def __str__(self):
        return f"{self.category}: {self.amount}"


class SavingsGoalType(models.TextChoices):
    MONTHLY = "monthly", "Monthly goal"
    LONG_TERM = "long_term", "Long-term goal"


class SavingsGoal(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="savings_goals",
    )
    title = models.CharField(max_length=160)
    target_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    current_saved = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    goal_type = models.CharField(
        max_length=16,
        choices=SavingsGoalType.choices,
        default=SavingsGoalType.LONG_TERM,
    )
    target_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(target_amount__gt=0),
                name="savings_goal_target_positive",
            ),
            models.CheckConstraint(
                condition=Q(current_saved__gte=0),
                name="savings_goal_saved_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(goal_type__in=SavingsGoalType.values),
                name="savings_goal_type_valid",
            ),
        ]

    def __str__(self):
        return f"{self.title} ({self.target_amount})"


class FinancialScenario(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="financial_scenarios",
    )
    name = models.CharField(max_length=160)
    monthly_income = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    savings_goal = models.ForeignKey(
        SavingsGoal,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scenarios",
    )
    goal_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    category_adjustments = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]

    def __str__(self):
        return f"{self.user_id}: {self.name}"
