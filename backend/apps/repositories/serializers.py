from rest_framework import serializers
from apps.accounts.serializers import UserSerializer
from .models import Repository, RepositoryBranch, RepositoryPermission


class RepositorySerializer(serializers.ModelSerializer):
    connection_label = serializers.CharField(source="github_connection.label", read_only=True, default="")
    pull_request_count = serializers.IntegerField(read_only=True, default=0)
    open_pr_count = serializers.IntegerField(read_only=True, default=0)
    branch_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Repository
        fields = [
            "id",
            "github_repo_id",
            "name",
            "full_name",
            "description",
            "html_url",
            "default_branch",
            "visibility",
            "primary_language",
            "languages",
            "auto_analyze_prs",
            "ai_review_enabled",
            "analysis_config",
            "webhook_configured",
            "connection_label",
            "pull_request_count",
            "open_pr_count",
            "branch_count",
            "last_synced_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "github_repo_id",
            "name",
            "full_name",
            "description",
            "html_url",
            "default_branch",
            "visibility",
            "primary_language",
            "languages",
            "webhook_configured",
            "connection_label",
            "pull_request_count",
            "open_pr_count",
            "branch_count",
            "last_synced_at",
            "created_at",
            "updated_at",
        ]


class RepositoryImportSerializer(serializers.Serializer):
    connection_id = serializers.UUIDField()
    full_name = serializers.CharField(max_length=255)
    sync_pull_requests = serializers.BooleanField(default=True)
    register_webhook = serializers.BooleanField(default=False)


class RepositoryUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Repository
        fields = ["auto_analyze_prs", "ai_review_enabled", "analysis_config"]


class RepositoryBranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = RepositoryBranch
        fields = ["id", "name", "head_sha", "is_protected", "is_default", "updated_at"]
        read_only_fields = fields


class RepositoryPermissionSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)

    class Meta:
        model = RepositoryPermission
        fields = ["id", "user", "access_level", "created_at", "updated_at"]
        read_only_fields = ["id", "user", "created_at", "updated_at"]


class RepositoryPermissionUpsertSerializer(serializers.Serializer):
    access_level = serializers.ChoiceField(choices=RepositoryPermission.ACCESS_CHOICES)
