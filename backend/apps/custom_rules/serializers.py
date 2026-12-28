import re
from rest_framework import serializers
from .models import CustomRule
from .evaluator import MAX_PATTERN_LEN


class CustomRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomRule
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "rule_type",
            "language",
            "pattern",
            "threshold_value",
            "severity",
            "is_enabled",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "created_at", "updated_at"]

    def validate(self, attrs):
        rule_type = attrs.get("rule_type", getattr(self.instance, "rule_type", CustomRule.TYPE_REGEX))
        pattern = attrs.get("pattern", getattr(self.instance, "pattern", ""))
        threshold = attrs.get("threshold_value", getattr(self.instance, "threshold_value", None))

        if rule_type in (CustomRule.TYPE_REGEX, CustomRule.TYPE_FORBIDDEN_IMPORT):
            if not (pattern or "").strip():
                raise serializers.ValidationError({"pattern": ["Pattern or module name is required for this rule type."]})
            if len(pattern) > MAX_PATTERN_LEN:
                raise serializers.ValidationError({"pattern": [f"Pattern must be {MAX_PATTERN_LEN} characters or fewer."]})
            if rule_type == CustomRule.TYPE_REGEX:
                try:
                    re.compile(pattern)
                except re.error as exc:
                    raise serializers.ValidationError({"pattern": [f"Invalid regular expression: {exc}"]})
        elif rule_type == CustomRule.TYPE_THRESHOLD and threshold is None:
            raise serializers.ValidationError({"threshold_value": ["A numeric threshold is required for threshold rules."]})
        return attrs
