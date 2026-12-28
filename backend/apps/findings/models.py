import uuid
from django.conf import settings
from django.db import models


class Finding(models.Model):
    SEVERITY_CRITICAL = "critical"
    SEVERITY_HIGH = "high"
    SEVERITY_MEDIUM = "medium"
    SEVERITY_LOW = "low"
    SEVERITY_INFO = "info"
    SEVERITY_CHOICES = [
        (SEVERITY_CRITICAL, "Critical"),
        (SEVERITY_HIGH, "High"),
        (SEVERITY_MEDIUM, "Medium"),
        (SEVERITY_LOW, "Low"),
        (SEVERITY_INFO, "Info"),
    ]

    SOURCE_STATIC = "static_analyzer"
    SOURCE_SECURITY = "security_scanner"
    SOURCE_AI = "ai_suggestion"
    SOURCE_CUSTOM = "custom_rule"
    SOURCE_CHOICES = [
        (SOURCE_STATIC, "Static Analyzer"),
        (SOURCE_SECURITY, "Security Scanner"),
        (SOURCE_AI, "AI Suggestion"),
        (SOURCE_CUSTOM, "Custom Rule"),
    ]

    STATUS_OPEN = "open"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_RESOLVED = "resolved"
    STATUS_IGNORED = "ignored"
    STATUS_CHOICES = [
        (STATUS_OPEN, "Open"),
        (STATUS_IN_PROGRESS, "In Progress"),
        (STATUS_RESOLVED, "Resolved"),
        (STATUS_IGNORED, "Ignored"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="findings",
    )
    repository = models.ForeignKey(
        "repositories.Repository",
        on_delete=models.CASCADE,
        related_name="findings",
    )
    fingerprint = models.CharField(max_length=64)
    title = models.CharField(max_length=300)
    description = models.TextField(blank=True, default="")
    severity = models.CharField(max_length=16, choices=SEVERITY_CHOICES, default=SEVERITY_MEDIUM, db_index=True)
    category = models.CharField(max_length=80, blank=True, default="quality", db_index=True)
    source_type = models.CharField(max_length=24, choices=SOURCE_CHOICES, default=SOURCE_STATIC, db_index=True)
    source_tool = models.CharField(max_length=60, db_index=True)
    rule_id = models.CharField(max_length=120, blank=True, default="")
    file_path = models.CharField(max_length=500, blank=True, default="")
    line_number = models.IntegerField(null=True, blank=True)
    end_line = models.IntegerField(null=True, blank=True)
    location_verified = models.BooleanField(default=True)
    evidence = models.TextField(blank=True, default="")
    recommended_fix = models.TextField(blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN, db_index=True)
    status_reason = models.TextField(blank=True, default="")
    is_verified = models.BooleanField(default=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_findings",
    )
    first_detected_at = models.DateTimeField(auto_now_add=True)
    last_detected_at = models.DateTimeField(auto_now_add=True, db_index=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "findings"
        ordering = ["-last_detected_at"]
        constraints = [
            models.UniqueConstraint(fields=["repository", "fingerprint"], name="uq_finding_repo_fingerprint"),
        ]
        indexes = [
            models.Index(fields=["organization", "status", "severity"]),
            models.Index(fields=["repository", "status", "-last_detected_at"]),
            models.Index(fields=["source_type", "source_tool"]),
        ]

    def __str__(self):
        return f"[{self.severity}] {self.title} ({self.source_tool})"


class FindingOccurrence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    finding = models.ForeignKey(Finding, on_delete=models.CASCADE, related_name="occurrences")
    analysis_run = models.ForeignKey(
        "analysis.AnalysisRun",
        on_delete=models.CASCADE,
        related_name="finding_occurrences",
    )
    pull_request = models.ForeignKey(
        "pull_requests.PullRequest",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="finding_occurrences",
    )
    commit_sha = models.CharField(max_length=64, blank=True, default="")
    file_path = models.CharField(max_length=500, blank=True, default="")
    line_number = models.IntegerField(null=True, blank=True)
    end_line = models.IntegerField(null=True, blank=True)
    snippet_hash = models.CharField(max_length=64, blank=True, default="")
    location_verified = models.BooleanField(default=True)
    detected_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "finding_occurrences"
        ordering = ["-detected_at"]
        indexes = [
            models.Index(fields=["analysis_run", "finding"]),
            models.Index(fields=["pull_request", "commit_sha"]),
        ]

    def __str__(self):
        return f"Occurrence({self.finding_id} @ {self.commit_sha[:7]})"
