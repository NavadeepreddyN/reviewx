from rest_framework import serializers
from apps.accounts.serializers import UserSerializer
from .models import Finding, FindingOccurrence


class FindingOccurrenceSerializer(serializers.ModelSerializer):
    pull_request_number = serializers.IntegerField(source="pull_request.number", read_only=True, default=None)

    class Meta:
        model = FindingOccurrence
        fields = [
            "id",
            "analysis_run",
            "pull_request",
            "pull_request_number",
            "commit_sha",
            "file_path",
            "line_number",
            "end_line",
            "location_verified",
            "detected_at",
        ]
        read_only_fields = fields


class FindingSerializer(serializers.ModelSerializer):
    repository_name = serializers.CharField(source="repository.full_name", read_only=True)
    assigned_to_user = UserSerializer(source="assigned_to", read_only=True)
    occurrence_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Finding
        fields = [
            "id",
            "repository",
            "repository_name",
            "fingerprint",
            "title",
            "description",
            "severity",
            "category",
            "source_type",
            "source_tool",
            "rule_id",
            "file_path",
            "line_number",
            "end_line",
            "location_verified",
            "evidence",
            "recommended_fix",
            "status",
            "status_reason",
            "is_verified",
            "assigned_to",
            "assigned_to_user",
            "occurrence_count",
            "first_detected_at",
            "last_detected_at",
            "resolved_at",
        ]
        read_only_fields = fields


class FindingDetailSerializer(FindingSerializer):
    occurrences = FindingOccurrenceSerializer(many=True, read_only=True)

    class Meta(FindingSerializer.Meta):
        fields = FindingSerializer.Meta.fields + ["occurrences"]
        read_only_fields = fields


class FindingUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Finding.STATUS_CHOICES, required=False)
    status_reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    assigned_to = serializers.UUIDField(required=False, allow_null=True)

    def validate(self, attrs):
        next_status = attrs.get("status")
        reason = (attrs.get("status_reason") or "").strip()
        if next_status == Finding.STATUS_IGNORED and not reason:
            raise serializers.ValidationError(
                {"status_reason": ["A reason is required when marking a finding as Ignored."]}
            )
        return attrs
