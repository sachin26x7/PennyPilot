from django.contrib import admin

from .models import Expense


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "amount", "category", "expense_date")
    list_filter = ("category", "payment_method", "expense_date")
    search_fields = ("title", "merchant_name", "user__username", "user__email")
