import uuid
from django.conf import settings
from django.db import models


class AnalysisRun(models.Model):
    STATUS_PENDING = "pending"
    STATUS_RUNNING = "running"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_PARTIAL = "partially_completed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_RUNNING, "Running"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
        (STATUS_PARTIAL, "Partially Completed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    TRIGGER_MANUAL = "manual"
    TRIGGER_WEBHOOK = "webhook"
    TRIGGER_SYNC = "sync"
    TRIGGER_CHOICES = [
        (TRIGGER_MANUAL, "Manual"),
        (TRIGGER_WEBHOOK, "Webhook"),
        (TRIGGER_SYNC, "Sync"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="analysis_runs",
    )
    repository = models.ForeignKey(
        "repositories.Repository",
        on_delete=models.CASCADE,
        related_name="analysis_runs",
    )
    pull_request = models.ForeignKey(
        "pull_requests.PullRequest",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="analysis_runs",
    )
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="triggered_analysis_runs",
    )
    commit_sha = models.CharField(max_length=64, blank=True, default="")
    trigger_type = models.CharField(max_length=16, choices=TRIGGER_CHOICES, default=TRIGGER_MANUAL)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    languages_detected = models.JSONField(default=list, blank=True)
    summary_metrics = models.JSONField(default=dict, blank=True)
    risk_score = models.IntegerField(null=True, blank=True)
    risk_breakdown = models.JSONField(default=dict, blank=True)
    osv_scan_status = models.CharField(max_length=24, default="not_applicable")
    github_check_run_id = models.BigIntegerField(null=True, blank=True)
    github_check_status = models.CharField(max_length=24, blank=True, default="")
    error_message = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "analysis_runs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "-created_at"]),
            models.Index(fields=["repository", "-created_at"]),
            models.Index(fields=["pull_request", "-created_at"]),
            models.Index(fields=["status", "-created_at"]),
        ]

    def __str__(self):
        return f"AnalysisRun({self.repository.full_name} {self.status})"


class AnalysisJob(models.Model):
    STATUS_PENDING = "pending"
    STATUS_RUNNING = "running"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_RUNNING, "Running"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis_run = models.OneToOneField(AnalysisRun, on_delete=models.CASCADE, related_name="job")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    priority = models.IntegerField(default=10)
    attempts = models.IntegerField(default=0)
    max_attempts = models.IntegerField(default=3)
    locked_by = models.CharField(max_length=120, blank=True, default="")
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(auto_now_add=True)
    last_error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "analysis_jobs"
        indexes = [
            models.Index(fields=["status", "next_attempt_at", "-priority"]),
        ]

    def __str__(self):
        return f"AnalysisJob({self.analysis_run_id} {self.status})"


class ToolExecution(models.Model):
    STATUS_SUCCEEDED = "succeeded"
    STATUS_FAILED = "failed"
    STATUS_UNAVAILABLE = "unavailable"
    STATUS_SKIPPED = "skipped"
    STATUS_NOT_CONFIGURED = "not_configured"
    STATUS_CHOICES = [
        (STATUS_SUCCEEDED, "Succeeded"),
        (STATUS_FAILED, "Failed"),
        (STATUS_UNAVAILABLE, "Unavailable"),
        (STATUS_SKIPPED, "Skipped"),
        (STATUS_NOT_CONFIGURED, "Not Configured"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis_run = models.ForeignKey(AnalysisRun, on_delete=models.CASCADE, related_name="tool_executions")
    tool_name = models.CharField(max_length=60)
    tool_version = models.CharField(max_length=40, blank=True, default="")
    status = models.CharField(max_length=24, choices=STATUS_CHOICES)
    duration_ms = models.IntegerField(default=0)
    findings_count = models.IntegerField(default=0)
    error_detail = models.TextField(blank=True, default="")
    executed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tool_executions"
        ordering = ["tool_name"]
        indexes = [models.Index(fields=["analysis_run", "tool_name"])]

    def __str__(self):
        return f"{self.tool_name}: {self.status}"


class AIReview(models.Model):
    STATUS_COMPLETED = "completed"
    STATUS_DISABLED = "disabled"
    STATUS_RATE_LIMITED = "rate_limited"
    STATUS_QUOTA_EXCEEDED = "quota_exceeded"
    STATUS_TIMEOUT = "timeout"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_COMPLETED, "Completed"),
        (STATUS_DISABLED, "Disabled"),
        (STATUS_RATE_LIMITED, "Rate Limited"),
        (STATUS_QUOTA_EXCEEDED, "Quota Exceeded"),
        (STATUS_TIMEOUT, "Timeout"),
        (STATUS_FAILED, "Failed"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis_run = models.ForeignKey(AnalysisRun, on_delete=models.CASCADE, related_name="ai_reviews")
    provider = models.CharField(max_length=32, blank=True, default="")
    model = models.CharField(max_length=120, blank=True, default="")
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_DISABLED)
    summary = models.TextField(blank=True, default="")
    recommendations = models.JSONField(default=list, blank=True)
    files_reviewed = models.IntegerField(default=0)
    redactions_applied = models.IntegerField(default=0)
    prompt_tokens = models.IntegerField(null=True, blank=True)
    completion_tokens = models.IntegerField(null=True, blank=True)
    latency_ms = models.IntegerField(default=0)
    error_detail = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ai_reviews"
        ordering = ["-created_at"]

    def __str__(self):
        return f"AIReview({self.provider}/{self.model} {self.status})"
