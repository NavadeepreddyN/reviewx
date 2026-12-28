from rest_framework import serializers
from .models import ChangedFile, PullRequest, PullRequestCommit


class PullRequestSerializer(serializers.ModelSerializer):
    repository_id = serializers.UUIDField(source="repository.id", read_only=True)
    repository_name = serializers.CharField(source="repository.full_name", read_only=True)

    class Meta:
        model = PullRequest
        fields = [
            "id",
            "repository_id",
            "repository_name",
            "number",
            "title",
            "description",
            "state",
            "draft",
            "author_login",
            "author_avatar_url",
            "html_url",
            "base_branch",
            "head_branch",
            "head_sha",
            "additions",
            "deletions",
            "changed_files_count",
            "commits_count",
            "merged_at",
            "github_created_at",
            "github_updated_at",
            "updated_at",
        ]
        read_only_fields = fields


class PullRequestCommitSerializer(serializers.ModelSerializer):
    class Meta:
        model = PullRequestCommit
        fields = ["id", "sha", "message", "author_login", "author_name", "html_url", "committed_at"]
        read_only_fields = fields


class ChangedFileSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChangedFile
        fields = [
            "id",
            "head_sha",
            "file_path",
            "previous_filename",
            "status",
            "language",
            "additions",
            "deletions",
            "changes",
            "blob_url",
            "patch",
            "patch_truncated",
        ]
        read_only_fields = fields
