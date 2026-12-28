from rest_framework import serializers
from .models import GitHubConnection, WebhookEvent


class GitHubConnectionSerializer(serializers.ModelSerializer):
    has_webhook_secret = serializers.SerializerMethodField()
    repository_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = GitHubConnection
        fields = [
            "id",
            "label",
            "auth_type",
            "github_login",
            "token_hint",
            "has_webhook_secret",
            "scopes",
            "status",
            "rate_limit_remaining",
            "repository_count",
            "last_verified_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_has_webhook_secret(self, obj) -> bool:
        return bool(obj.webhook_secret_encrypted)


class GitHubConnectionCreateSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=120, min_length=2)
    auth_type = serializers.ChoiceField(choices=GitHubConnection.AUTH_TYPE_CHOICES, default=GitHubConnection.AUTH_PAT)
    access_token = serializers.CharField(min_length=10, write_only=True, trim_whitespace=True)
    webhook_secret = serializers.CharField(
        required=False, allow_blank=True, default="", write_only=True, trim_whitespace=True
    )


class WebhookEventSerializer(serializers.ModelSerializer):
    repository_name = serializers.CharField(source="repository.full_name", read_only=True, default="")

    class Meta:
        model = WebhookEvent
        fields = [
            "id",
            "delivery_id",
            "repository_name",
            "event_type",
            "action",
            "signature_valid",
            "processing_status",
            "error_message",
            "payload_summary",
            "received_at",
            "processed_at",
        ]
        read_only_fields = fields
