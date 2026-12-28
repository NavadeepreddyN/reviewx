import uuid
from django.db import models


class QualityMetric(models.Model):
    METRIC_CC = "cyclomatic_complexity"
    METRIC_MI = "maintainability_index"
    METRIC_LOC = "lines_of_code"
    METRIC_COMMENTS = "comment_lines"
    METRIC_SMELLS = "code_smells"
    METRIC_DUPLICATION = "duplication_pct"
    METRIC_DEBT = "technical_debt_minutes"
    METRIC_CHOICES = [
        (METRIC_CC, "Cyclomatic Complexity"),
        (METRIC_MI, "Maintainability Index"),
        (METRIC_LOC, "Lines of Code"),
        (METRIC_COMMENTS, "Comment Lines"),
        (METRIC_SMELLS, "Code Smells"),
        (METRIC_DUPLICATION, "Duplication (%)"),
        (METRIC_DEBT, "Technical Debt (min)"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="quality_metrics",
    )
    repository = models.ForeignKey(
        "repositories.Repository",
        on_delete=models.CASCADE,
        related_name="quality_metrics",
    )
    analysis_run = models.ForeignKey(
        "analysis.AnalysisRun",
        on_delete=models.CASCADE,
        related_name="quality_metrics",
    )
    file_path = models.CharField(max_length=500, blank=True, default="")
    metric_type = models.CharField(max_length=40, choices=METRIC_CHOICES, db_index=True)
    value = models.FloatField()
    unit = models.CharField(max_length=24, blank=True, default="")
    source_tool = models.CharField(max_length=60, default="radon")
    details = models.JSONField(default=dict, blank=True)
    measured_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "quality_metrics"
        ordering = ["-measured_at"]
        indexes = [
            models.Index(fields=["organization", "metric_type", "-measured_at"]),
            models.Index(fields=["repository", "metric_type", "-measured_at"]),
            models.Index(fields=["analysis_run", "file_path"]),
        ]

    def __str__(self):
        return f"{self.metric_type}={self.value} ({self.file_path or 'aggregate'})"
