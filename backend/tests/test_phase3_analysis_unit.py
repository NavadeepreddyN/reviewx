"""Phase 3 pure unit tests (no live database, external network, or CLI installs required)."""
import json
from unittest.mock import MagicMock, patch
import requests

from analyzers.base import NormalizedFinding
from analyzers.js_semgrep_runners import parse_eslint_json, parse_semgrep_json
from analyzers.python_runners import parse_bandit_json, parse_radon_cc_json, parse_radon_mi_json, parse_ruff_json, run_ruff
from analyzers.secret_scanner import redact_secrets, scan_files_for_secrets
from apps.findings.services import calculate_risk_breakdown, compute_finding_fingerprint
from apps.integrations.github_client import GitHubClient
from apps.security.manifest_parsers import extract_dependencies_from_files, parse_package_lock_json, parse_requirements_txt
from apps.security.osv_client import parse_osv_vuln_payload, query_osv_batch


class TestFingerprintingAndRisk:
    def test_fingerprint_is_stable_across_whitespace_and_distinct_by_source(self):
        fp1 = compute_finding_fingerprint("repo-1", "static_analyzer", "ruff", "F401", "app/main.py", "unused   import os")
        fp2 = compute_finding_fingerprint("repo-1", "static_analyzer", "ruff", "F401", "app/main.py", "unused import os")
        fp_ai = compute_finding_fingerprint("repo-1", "ai_suggestion", "groq", "F401", "app/main.py", "unused import os")
        assert fp1 == fp2
        assert fp1 != fp_ai

    def test_risk_breakdown_excludes_unverified_ai_suggestions(self):
        findings = [
            NormalizedFinding("Crit", "d", "critical", "security", "security_scanner", "bandit", is_verified=True),
            NormalizedFinding("High", "d", "high", "security", "security_scanner", "semgrep", is_verified=True),
            NormalizedFinding("AI Adv", "d", "critical", "bug", "ai_suggestion", "groq", is_verified=False),
        ]
        score, breakdown = calculate_risk_breakdown(findings)
        assert score == 35  # 25 + 10; AI advisory contributes 0
        assert breakdown["ai_advisory_count"] == 1
        assert breakdown["verified_counts"]["critical"] == 1
        assert breakdown["verified_counts"]["high"] == 1


class TestSecretScanner:
    def test_detects_and_redacts_secrets(self):
        fake_gh = "ghp_" + "A1B2C3D4E5F6" * 3
        raw = f"TOKEN = '{fake_gh}'\nSAFE = 'hello'\n"
        res = scan_files_for_secrets({"config.py": raw})
        assert res.status == "succeeded"
        assert len(res.findings) == 1
        assert fake_gh not in res.findings[0].evidence
        assert "[REDACTED_SECRET]" in res.findings[0].evidence

        cleaned, count = redact_secrets(raw)
        assert count == 1
        assert fake_gh not in cleaned


class TestAnalyzerParsers:
    def test_ruff_parser(self):
        sample = json.dumps(
            [
                {
                    "code": "F401",
                    "message": "`os` imported but unused",
                    "filename": "/tmp/run/app/views.py",
                    "location": {"row": 3},
                    "end_location": {"row": 3},
                }
            ]
        )
        out = parse_ruff_json(sample, "/tmp/run")
        assert len(out) == 1
        assert out[0].file_path == "app/views.py"
        assert out[0].rule_id == "F401"
        assert out[0].line_number == 3

    def test_bandit_parser(self):
        sample = json.dumps(
            {
                "results": [
                    {
                        "test_id": "B602",
                        "issue_text": "subprocess call with shell=True",
                        "issue_severity": "HIGH",
                        "issue_cwe": {"id": 78},
                        "filename": "/tmp/run/runner.py",
                        "line_number": 12,
                        "code": "subprocess.run(cmd, shell=True)",
                    }
                ]
            }
        )
        out = parse_bandit_json(sample, "/tmp/run")
        assert len(out) == 1
        assert out[0].severity == "high"
        assert "CWE-78" in out[0].description

    def test_radon_cc_and_mi_parsers(self):
        cc_sample = json.dumps(
            {"/tmp/run/big.py": [{"name": "huge_fn", "complexity": 16, "rank": "C", "lineno": 10, "endline": 80}]}
        )
        metrics, findings = parse_radon_cc_json(cc_sample, "/tmp/run")
        assert metrics[0].value == 16.0
        assert len(findings) == 1
        assert findings[0].category == "complexity"

        mi_sample = json.dumps({"/tmp/run/big.py": {"mi": 64.25, "rank": "A"}})
        mi_metrics = parse_radon_mi_json(mi_sample, "/tmp/run")
        assert mi_metrics[0].value == 64.25

    def test_eslint_and_semgrep_parsers(self):
        eslint_sample = json.dumps(
            [{"filePath": "/tmp/run/a.js", "messages": [{"ruleId": "no-eval", "severity": 2, "message": "eval can be harmful", "line": 4}]}]
        )
        ef = parse_eslint_json(eslint_sample, "/tmp/run")
        assert ef[0].rule_id == "no-eval"
        assert ef[0].severity == "medium"

        semgrep_sample = json.dumps(
            {
                "results": [
                    {
                        "check_id": "python.lang.security.audit.exec",
                        "path": "/tmp/run/a.py",
                        "start": {"line": 8},
                        "end": {"line": 8},
                        "extra": {"severity": "ERROR", "message": "Avoid exec()", "lines": "exec(x)"},
                    }
                ]
            }
        )
        sf = parse_semgrep_json(semgrep_sample, "/tmp/run")
        assert sf[0].severity == "high"
        assert sf[0].source_tool == "semgrep"

    def test_missing_binary_reports_unavailable_honestly(self):
        with patch("analyzers.python_runners.detect_binary", return_value=None):
            res = run_ruff("/tmp/run", ["a.py"])
        assert res.status == "unavailable"


class TestManifestAndOSV:
    def test_parse_requirements_and_lockfile(self):
        reqs = parse_requirements_txt("Django==5.1.2\nrequests[security]==2.31.0 # comment\n-r base.txt\n")
        assert [(d.ecosystem, d.name, d.version) for d in reqs] == [
            ("PyPI", "Django", "5.1.2"),
            ("PyPI", "requests", "2.31.0"),
        ]

        lock = json.dumps({"packages": {"": {"name": "app"}, "node_modules/lodash": {"version": "4.17.20"}}})
        npm_deps = parse_package_lock_json(lock)
        assert [(d.ecosystem, d.name, d.version) for d in npm_deps] == [("npm", "lodash", "4.17.20")]

    def test_osv_parsing_and_error_honesty(self):
        coords = extract_dependencies_from_files({"requirements.txt": "requests==2.19.0\n"})
        raw_vulns = [
            {
                "id": "GHSA-test-1234",
                "summary": "Redirect vulnerability",
                "database_specific": {"severity": "HIGH"},
                "affected": [{"package": {"name": "requests"}, "ranges": [{"events": [{"introduced": "0"}, {"fixed": "2.20.0"}]}]}],
            }
        ]
        parsed = parse_osv_vuln_payload(coords[0], raw_vulns)
        assert parsed[0].fixed_version == "2.20.0"
        assert parsed[0].severity == "high"

        mock_session = MagicMock()
        mock_session.post.side_effect = requests.Timeout("osv down")
        res = query_osv_batch(coords, session=mock_session, use_db_cache=False)
        assert res.status == "failed"

        ok_resp = MagicMock(status_code=200)
        ok_resp.json.return_value = {"results": [{"vulns": raw_vulns}]}
        mock_session.post.side_effect = None
        mock_session.post.return_value = ok_resp
        ok_res = query_osv_batch(coords, session=mock_session, use_db_cache=False)
        assert ok_res.status == "completed"
        assert len(ok_res.vulnerabilities) == 1


class TestGitHubChecksPayload:
    def test_create_check_run_caps_annotations_at_50(self):
        client = GitHubClient("ghp_test")
        annotations = [{"path": "a.py", "start_line": i, "end_line": i, "annotation_level": "warning", "message": "x"} for i in range(1, 75)]
        mock_resp = MagicMock(status_code=201, headers={}, content=b'{"id": 99}', text='{"id": 99}')
        mock_resp.json.return_value = {"id": 99}
        with patch.object(client.session, "request", return_value=mock_resp) as mock_req:
            client.create_check_run("acme/app", "abc123", "ReviewX", "action_required", "Title", "Summary", annotations)
        sent_payload = mock_req.call_args.kwargs["json"]
        assert len(sent_payload["output"]["annotations"]) == 50
