from django.conf import settings
from django.db import models


class AnomalyDismissal(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="anomaly_dismissals",
    )
    anomaly_key = models.CharField(max_length=120)
    reason = models.CharField(max_length=255, blank=True)
    dismissed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-dismissed_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "anomaly_key"],
                name="unique_user_anomaly_dismissal",
            ),
        ]

    def __str__(self):
        return f"{self.user_id}:{self.anomaly_key}"
