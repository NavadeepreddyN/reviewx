import uuid
from django.db import models


class SecurityVulnerability(models.Model):
    SEVERITY_CRITICAL = "critical"
    SEVERITY_HIGH = "high"
    SEVERITY_MEDIUM = "medium"
    SEVERITY_LOW = "low"
    SEVERITY_UNKNOWN = "unknown"
    SEVERITY_CHOICES = [
        (SEVERITY_CRITICAL, "Critical"),
        (SEVERITY_HIGH, "High"),
        (SEVERITY_MEDIUM, "Medium"),
        (SEVERITY_LOW, "Low"),
        (SEVERITY_UNKNOWN, "Unknown"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="security_vulnerabilities",
    )
    repository = models.ForeignKey(
        "repositories.Repository",
        on_delete=models.CASCADE,
        related_name="security_vulnerabilities",
    )
    analysis_run = models.ForeignKey(
        "analysis.AnalysisRun",
        on_delete=models.CASCADE,
        related_name="security_vulnerabilities",
    )
    finding = models.ForeignKey(
        "findings.Finding",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vulnerabilities",
    )
    ecosystem = models.CharField(max_length=40, db_index=True)
    package_name = models.CharField(max_length=200, db_index=True)
    installed_version = models.CharField(max_length=80)
    fixed_version = models.CharField(max_length=80, blank=True, default="")
    vuln_id = models.CharField(max_length=80, db_index=True)
    severity = models.CharField(max_length=16, choices=SEVERITY_CHOICES, default=SEVERITY_UNKNOWN, db_index=True)
    cvss_score = models.FloatField(null=True, blank=True)
    summary = models.TextField(blank=True, default="")
    remediation = models.TextField(blank=True, default="")
    references = models.JSONField(default=list, blank=True)
    manifest_path = models.CharField(max_length=500, blank=True, default="")
    source = models.CharField(max_length=40, default="osv")
    detected_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "security_vulnerabilities"
        ordering = ["-detected_at"]
        indexes = [
            models.Index(fields=["organization", "severity", "-detected_at"]),
            models.Index(fields=["repository", "package_name", "vuln_id"]),
        ]

    def __str__(self):
        return f"{self.vuln_id} ({self.package_name}=={self.installed_version})"


class OSVAdvisoryCache(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ecosystem = models.CharField(max_length=40)
    package_name = models.CharField(max_length=200)
    version = models.CharField(max_length=80)
    payload = models.JSONField(default=dict, blank=True)
    fetched_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "osv_advisory_cache"
        constraints = [
            models.UniqueConstraint(fields=["ecosystem", "package_name", "version"], name="uq_osv_cache_pkg_ver"),
        ]

    def __str__(self):
        return f"OSVCache({self.ecosystem}:{self.package_name}@{self.version})"
