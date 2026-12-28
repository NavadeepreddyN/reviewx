"""Phase 5 pure unit tests for Custom Rules evaluation and Findings validation."""
from types import SimpleNamespace

from apps.custom_rules.evaluator import evaluate_org_custom_rules, evaluate_rule_against_files
from apps.custom_rules.serializers import CustomRuleSerializer
from apps.findings.serializers import FindingUpdateSerializer


class TestCustomRulesEvaluator:
    def test_regex_rule_matches_expected_language(self):
        rule = SimpleNamespace(
            is_enabled=True,
            rule_type="regex",
            name="No TODO security",
            slug="no-todo-security",
            language="python",
            pattern=r"TODO\(security\)",
            severity="high",
            description="Resolve security TODOs before merge.",
        )
        files = {
            "app/auth.py": "def f():\n    # TODO(security): validate token\n    return True\n",
            "web/app.js": "// TODO(security): ignored for python-only rule\n",
        }
        findings = evaluate_rule_against_files(rule, files)
        assert len(findings) == 1
        assert findings[0].file_path == "app/auth.py"
        assert findings[0].line_number == 2
        assert findings[0].source_type == "custom_rule"

    def test_forbidden_import_rule_uses_python_ast(self):
        rule = SimpleNamespace(
            is_enabled=True,
            rule_type="forbidden_import",
            name="Ban pickle",
            slug="ban-pickle",
            language="python",
            pattern="pickle",
            severity="critical",
            description="Avoid insecure deserialization.",
        )
        files = {
            "bad.py": "import os\nimport pickle\n# import pickle in comment\n",
            "also_bad.py": "from pickle import loads\n",
        }
        findings = evaluate_rule_against_files(rule, files)
        assert len(findings) == 2
        assert {f.file_path for f in findings} == {"bad.py", "also_bad.py"}
        assert all(f.severity == "critical" for f in findings)

    def test_disabled_or_invalid_regex_rules_do_not_crash(self):
        disabled = SimpleNamespace(is_enabled=False, rule_type="regex", name="Off", slug="off", language="any", pattern="x", severity="low", description="")
        bad_re = SimpleNamespace(is_enabled=True, rule_type="regex", name="Bad", slug="bad", language="any", pattern="[unclosed", severity="low", description="")
        res = evaluate_org_custom_rules([disabled, bad_re], {"a.py": "x = 1"})
        assert res.status == "succeeded"
        assert res.findings == []

    def test_custom_rule_serializer_rejects_bad_regex_and_missing_threshold(self):
        s_bad_re = CustomRuleSerializer(data={"name": "Bad", "rule_type": "regex", "pattern": "(unclosed", "severity": "low"})
        assert not s_bad_re.is_valid()
        assert "pattern" in s_bad_re.errors

        s_no_thresh = CustomRuleSerializer(data={"name": "CC Max", "rule_type": "threshold", "severity": "medium"})
        assert not s_no_thresh.is_valid()
        assert "threshold_value" in s_no_thresh.errors


class TestFindingsLifecycleValidation:
    def test_ignored_status_requires_reason(self):
        s_missing = FindingUpdateSerializer(data={"status": "ignored", "status_reason": ""})
        assert not s_missing.is_valid()
        assert "status_reason" in s_missing.errors

        s_ok = FindingUpdateSerializer(data={"status": "ignored", "status_reason": "False positive in test fixture"})
        assert s_ok.is_valid()

    def test_invalid_status_rejected(self):
        s_bad = FindingUpdateSerializer(data={"status": "suppressed"})
        assert not s_bad.is_valid()
        assert "status" in s_bad.errors
