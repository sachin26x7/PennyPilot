from django.contrib import admin

from .models import CategoryBudget, FinancialScenario, MonthlyBudget, SavingsGoal


class CategoryBudgetInline(admin.TabularInline):
    model = CategoryBudget
    extra = 0


@admin.register(MonthlyBudget)
class MonthlyBudgetAdmin(admin.ModelAdmin):
    list_display = ("user", "year", "month", "amount")
    list_filter = ("year", "month")
    inlines = [CategoryBudgetInline]


admin.site.register(SavingsGoal)
admin.site.register(FinancialScenario)
