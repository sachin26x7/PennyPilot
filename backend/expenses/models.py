from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class ExpenseCategory(models.TextChoices):
    FOOD = "food", "Food & Dining"
    TRANSPORTATION = "transportation", "Transportation"
    HOUSING = "housing", "Housing"
    UTILITIES = "utilities", "Utilities"
    HEALTHCARE = "healthcare", "Healthcare"
    SHOPPING = "shopping", "Shopping"
    ENTERTAINMENT = "entertainment", "Entertainment"
    EDUCATION = "education", "Education"
    TRAVEL = "travel", "Travel"
    PERSONAL_CARE = "personal_care", "Personal Care"
    OTHER = "other", "Other"


class PaymentMethod(models.TextChoices):
    CASH = "cash", "Cash"
    UPI = "upi", "UPI"
    DEBIT_CARD = "debit_card", "Debit card"
    CREDIT_CARD = "credit_card", "Credit card"
    NET_BANKING = "net_banking", "Net banking"
    WALLET = "wallet", "Wallet"
    OTHER = "other", "Other"


class Expense(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="expenses",
    )
    title = models.CharField(max_length=160)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    category = models.CharField(max_length=32, choices=ExpenseCategory.choices)
    expense_date = models.DateField()
    payment_method = models.CharField(max_length=24, choices=PaymentMethod.choices)
    description = models.TextField(blank=True)
    merchant_name = models.CharField(max_length=160, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-expense_date", "-id"]
        indexes = [
            models.Index(fields=["user", "expense_date"], name="expense_user_date_idx"),
            models.Index(
                fields=["user", "category", "expense_date"],
                name="expense_user_cat_date_idx",
            ),
            models.Index(
                fields=["user", "payment_method", "expense_date"],
                name="expense_user_pay_date_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="expense_amount_positive",
            ),
            models.CheckConstraint(
                condition=Q(category__in=ExpenseCategory.values),
                name="expense_category_valid",
            ),
            models.CheckConstraint(
                condition=Q(payment_method__in=PaymentMethod.values),
                name="expense_payment_valid",
            ),
        ]

    def __str__(self):
        return f"{self.title} ({self.amount})"


class IncomeSource(models.TextChoices):
    SALARY = "salary", "Salary"
    FREELANCE = "freelance", "Freelance"
    BUSINESS = "business", "Business"
    INVESTMENT = "investment", "Investment"
    GIFT = "gift", "Gift"
    OTHER = "other", "Other"


class Income(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="incomes",
    )
    title = models.CharField(max_length=160)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    source = models.CharField(
        max_length=24,
        choices=IncomeSource.choices,
        default=IncomeSource.SALARY,
    )
    income_date = models.DateField()
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-income_date", "-id"]
        indexes = [
            models.Index(fields=["user", "income_date"], name="income_user_date_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="income_amount_positive",
            ),
            models.CheckConstraint(
                condition=Q(source__in=IncomeSource.values),
                name="income_source_valid",
            ),
        ]

    def __str__(self):
        return f"{self.title} (+{self.amount})"
