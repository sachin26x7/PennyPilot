from django.contrib import admin

from .models import AnomalyDismissal


@admin.register(AnomalyDismissal)
class AnomalyDismissalAdmin(admin.ModelAdmin):
    list_display = ("user", "anomaly_key", "reason", "dismissed_at")
    search_fields = ("user__username", "anomaly_key", "reason")
    list_filter = ("dismissed_at",)
