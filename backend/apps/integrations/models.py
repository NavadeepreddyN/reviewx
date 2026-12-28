import uuid
from django.conf import settings
from django.db import models
from .crypto import decrypt_secret, encrypt_secret, mask_secret


class GitHubConnection(models.Model):
    AUTH_PAT = "pat"
    AUTH_OAUTH = "oauth"
    AUTH_GITHUB_APP = "github_app"
    AUTH_TYPE_CHOICES = [
        (AUTH_PAT, "Personal Access Token"),
        (AUTH_OAUTH, "GitHub OAuth Sign-in"),
        (AUTH_GITHUB_APP, "GitHub App Installation"),
    ]

    STATUS_ACTIVE = "active"
    STATUS_INVALID = "invalid"
    STATUS_RATE_LIMITED = "rate_limited"
    STATUS_REVOKED = "revoked"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_INVALID, "Invalid"),
        (STATUS_RATE_LIMITED, "Rate Limited"),
        (STATUS_REVOKED, "Revoked"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="github_connections",
    )
    label = models.CharField(max_length=120)
    auth_type = models.CharField(max_length=20, choices=AUTH_TYPE_CHOICES, default=AUTH_PAT)
    github_login = models.CharField(max_length=120, blank=True, default="")
    encrypted_token = models.TextField()
    token_hint = models.CharField(max_length=32, blank=True, default="")
    webhook_secret_encrypted = models.TextField(blank=True, default="")
    scopes = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    rate_limit_remaining = models.IntegerField(null=True, blank=True)
    last_verified_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_github_connections",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "github_connections"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "status"])]

    def __str__(self):
        return f"{self.label} ({self.organization.slug})"

    def set_token(self, raw_token: str) -> None:
        self.encrypted_token = encrypt_secret(raw_token.strip())
        self.token_hint = mask_secret(raw_token.strip())

    def get_token(self) -> str:
        return decrypt_secret(self.encrypted_token)

    def set_webhook_secret(self, raw_secret: str) -> None:
        self.webhook_secret_encrypted = encrypt_secret(raw_secret.strip()) if raw_secret else ""

    def get_webhook_secret(self) -> str:
        return decrypt_secret(self.webhook_secret_encrypted) if self.webhook_secret_encrypted else ""


class WebhookEvent(models.Model):
    STATUS_RECEIVED = "received"
    STATUS_PROCESSED = "processed"
    STATUS_IGNORED = "ignored"
    STATUS_DUPLICATE = "duplicate"
    STATUS_FAILED = "failed"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = [
        (STATUS_RECEIVED, "Received"),
        (STATUS_PROCESSED, "Processed"),
        (STATUS_IGNORED, "Ignored"),
        (STATUS_DUPLICATE, "Duplicate"),
        (STATUS_FAILED, "Failed"),
        (STATUS_REJECTED, "Rejected"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    delivery_id = models.CharField(max_length=120, unique=True)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="webhook_events",
    )
    repository = models.ForeignKey(
        "repositories.Repository",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="webhook_events",
    )
    event_type = models.CharField(max_length=60, db_index=True)
    action = models.CharField(max_length=60, blank=True, default="")
    signature_valid = models.BooleanField(default=False)
    processing_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_RECEIVED)
    error_message = models.TextField(blank=True, default="")
    payload_summary = models.JSONField(default=dict, blank=True)
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "webhook_events"
        ordering = ["-received_at"]
        indexes = [
            models.Index(fields=["organization", "-received_at"]),
            models.Index(fields=["repository", "-received_at"]),
            models.Index(fields=["processing_status", "-received_at"]),
        ]

    def __str__(self):
        return f"Webhook({self.event_type}:{self.action} {self.processing_status})"
