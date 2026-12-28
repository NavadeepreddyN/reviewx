import uuid
from django.conf import settings
from django.db import models


class Repository(models.Model):
    VISIBILITY_PUBLIC = "public"
    VISIBILITY_PRIVATE = "private"
    VISIBILITY_CHOICES = [
        (VISIBILITY_PUBLIC, "Public"),
        (VISIBILITY_PRIVATE, "Private"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="repositories",
    )
    github_connection = models.ForeignKey(
        "integrations.GitHubConnection",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="repositories",
    )
    github_repo_id = models.BigIntegerField(db_index=True)
    name = models.CharField(max_length=150)
    full_name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    html_url = models.URLField(max_length=500, blank=True, default="")
    default_branch = models.CharField(max_length=120, default="main")
    visibility = models.CharField(max_length=16, choices=VISIBILITY_CHOICES, default=VISIBILITY_PRIVATE)
    primary_language = models.CharField(max_length=60, blank=True, default="")
    languages = models.JSONField(default=dict, blank=True)
    auto_analyze_prs = models.BooleanField(default=True)
    ai_review_enabled = models.BooleanField(default=False)
    analysis_config = models.JSONField(default=dict, blank=True)
    webhook_id = models.BigIntegerField(null=True, blank=True)
    webhook_configured = models.BooleanField(default=False)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="imported_repositories",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "repositories"
        ordering = ["full_name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "full_name"], name="uq_repo_org_fullname"),
        ]
        indexes = [
            models.Index(fields=["organization", "updated_at"]),
            models.Index(fields=["full_name"]),
        ]

    def __str__(self):
        return self.full_name


class RepositoryBranch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    repository = models.ForeignKey(Repository, on_delete=models.CASCADE, related_name="branches")
    name = models.CharField(max_length=150)
    head_sha = models.CharField(max_length=64, blank=True, default="")
    is_protected = models.BooleanField(default=False)
    is_default = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "repository_branches"
        ordering = ["-is_default", "name"]
        constraints = [
            models.UniqueConstraint(fields=["repository", "name"], name="uq_repo_branch"),
        ]

    def __str__(self):
        return f"{self.repository.full_name}:{self.name}"


class RepositoryPermission(models.Model):
    ACCESS_READ = "read"
    ACCESS_WRITE = "write"
    ACCESS_ADMIN = "admin"
    ACCESS_CHOICES = [
        (ACCESS_READ, "Read"),
        (ACCESS_WRITE, "Write / Analyze"),
        (ACCESS_ADMIN, "Admin"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    repository = models.ForeignKey(Repository, on_delete=models.CASCADE, related_name="permissions")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="repository_permissions",
    )
    access_level = models.CharField(max_length=16, choices=ACCESS_CHOICES, default=ACCESS_READ)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "repository_permissions"
        constraints = [
            models.UniqueConstraint(fields=["repository", "user"], name="uq_repo_user_permission"),
        ]

    def __str__(self):
        return f"{self.user_id} -> {self.repository.full_name} ({self.access_level})"
