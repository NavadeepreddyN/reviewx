import uuid
from django.conf import settings
from django.db import models


class Notification(models.Model):
    EVENT_TYPES = [
        ("finding.new", "New Finding"),
        ("finding.critical", "Critical Finding Detected"),
        ("finding.assigned", "Finding Assigned"),
        ("vulnerability.high", "High-Severity Vulnerability"),
        ("analysis.completed", "Analysis Completed"),
        ("analysis.failed", "Analysis Failed"),
        ("pr.updated", "Pull Request Updated"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    event_type = models.CharField(max_length=40, choices=EVENT_TYPES)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, default="")
    entity_type = models.CharField(max_length=60, blank=True, default="")
    entity_id = models.CharField(max_length=120, blank=True, default="")
    action_url = models.CharField(max_length=300, blank=True, default="")
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "-created_at"]),
            models.Index(fields=["organization", "recipient", "-created_at"]),
        ]

    def __str__(self):
        return f"Notification({self.event_type} -> {self.recipient_id})"
