from rest_framework import serializers
from .models import AIReview, AnalysisRun, ToolExecution


class ToolExecutionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ToolExecution
        fields = ["id", "tool_name", "tool_version", "status", "duration_ms", "findings_count", "error_detail", "executed_at"]
        read_only_fields = fields


class AIReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIReview
        fields = [
            "id",
            "provider",
            "model",
            "status",
            "summary",
            "recommendations",
            "files_reviewed",
            "redactions_applied",
            "prompt_tokens",
            "completion_tokens",
            "latency_ms",
            "error_detail",
            "created_at",
        ]
        read_only_fields = fields


class AnalysisRunSerializer(serializers.ModelSerializer):
    repository_name = serializers.CharField(source="repository.full_name", read_only=True)
    pull_request_number = serializers.IntegerField(source="pull_request.number", read_only=True, default=None)
    pull_request_title = serializers.CharField(source="pull_request.title", read_only=True, default="")
    tool_executions = ToolExecutionSerializer(many=True, read_only=True)
    ai_reviews = AIReviewSerializer(many=True, read_only=True)

    class Meta:
        model = AnalysisRun
        fields = [
            "id",
            "repository",
            "repository_name",
            "pull_request",
            "pull_request_number",
            "pull_request_title",
            "commit_sha",
            "trigger_type",
            "status",
            "languages_detected",
            "summary_metrics",
            "risk_score",
            "risk_breakdown",
            "osv_scan_status",
            "github_check_run_id",
            "github_check_status",
            "error_message",
            "tool_executions",
            "ai_reviews",
            "started_at",
            "completed_at",
            "created_at",
        ]
        read_only_fields = fields
