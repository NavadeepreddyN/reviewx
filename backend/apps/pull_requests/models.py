import uuid
from django.db import models


class PullRequest(models.Model):
    STATE_OPEN = "open"
    STATE_CLOSED = "closed"
    STATE_MERGED = "merged"
    STATE_CHOICES = [
        (STATE_OPEN, "Open"),
        (STATE_CLOSED, "Closed"),
        (STATE_MERGED, "Merged"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    repository = models.ForeignKey(
        "repositories.Repository",
        on_delete=models.CASCADE,
        related_name="pull_requests",
    )
    github_pr_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    number = models.IntegerField()
    title = models.CharField(max_length=300)
    description = models.TextField(blank=True, default="")
    state = models.CharField(max_length=16, choices=STATE_CHOICES, default=STATE_OPEN, db_index=True)
    draft = models.BooleanField(default=False)
    author_login = models.CharField(max_length=120, blank=True, default="")
    author_avatar_url = models.URLField(max_length=500, blank=True, default="")
    html_url = models.URLField(max_length=500, blank=True, default="")
    base_branch = models.CharField(max_length=150, blank=True, default="")
    head_branch = models.CharField(max_length=150, blank=True, default="")
    head_sha = models.CharField(max_length=64, blank=True, default="", db_index=True)
    additions = models.IntegerField(default=0)
    deletions = models.IntegerField(default=0)
    changed_files_count = models.IntegerField(default=0)
    commits_count = models.IntegerField(default=0)
    merged_at = models.DateTimeField(null=True, blank=True)
    github_created_at = models.DateTimeField(null=True, blank=True)
    github_updated_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "pull_requests"
        ordering = ["-github_updated_at", "-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["repository", "number"], name="uq_pr_repo_number"),
        ]
        indexes = [
            models.Index(fields=["repository", "state", "-github_updated_at"]),
        ]

    def __str__(self):
        return f"{self.repository.full_name}#{self.number}"


class PullRequestCommit(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    pull_request = models.ForeignKey(PullRequest, on_delete=models.CASCADE, related_name="commits")
    sha = models.CharField(max_length=64)
    message = models.TextField(blank=True, default="")
    author_login = models.CharField(max_length=120, blank=True, default="")
    author_name = models.CharField(max_length=150, blank=True, default="")
    html_url = models.URLField(max_length=500, blank=True, default="")
    committed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "pull_request_commits"
        ordering = ["-committed_at", "-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["pull_request", "sha"], name="uq_pr_commit_sha"),
        ]

    def __str__(self):
        return f"{self.pull_request}@{self.sha[:7]}"


class ChangedFile(models.Model):
    STATUS_ADDED = "A"
    STATUS_MODIFIED = "M"
    STATUS_DELETED = "D"
    STATUS_RENAMED = "R"
    STATUS_CHOICES = [
        (STATUS_ADDED, "Added"),
        (STATUS_MODIFIED, "Modified"),
        (STATUS_DELETED, "Deleted"),
        (STATUS_RENAMED, "Renamed"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    pull_request = models.ForeignKey(PullRequest, on_delete=models.CASCADE, related_name="changed_files")
    head_sha = models.CharField(max_length=64, db_index=True)
    file_path = models.CharField(max_length=500)
    previous_filename = models.CharField(max_length=500, blank=True, default="")
    status = models.CharField(max_length=1, choices=STATUS_CHOICES, default=STATUS_MODIFIED)
    language = models.CharField(max_length=60, blank=True, default="Other")
    additions = models.IntegerField(default=0)
    deletions = models.IntegerField(default=0)
    changes = models.IntegerField(default=0)
    blob_url = models.URLField(max_length=500, blank=True, default="")
    patch = models.TextField(blank=True, default="")
    patch_truncated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "changed_files"
        ordering = ["file_path"]
        constraints = [
            models.UniqueConstraint(fields=["pull_request", "head_sha", "file_path"], name="uq_changed_file_rev"),
        ]
        indexes = [
            models.Index(fields=["pull_request", "head_sha"]),
            models.Index(fields=["language"]),
        ]

    def __str__(self):
        return f"{self.file_path} ({self.status})"
