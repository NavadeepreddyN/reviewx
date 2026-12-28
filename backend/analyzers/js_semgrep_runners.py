"""ESLint (isolated config), Semgrep CE, and SonarQube Community Build runners."""
import json
import subprocess
from django.conf import settings
import requests
from .base import AnalyzerResult, NormalizedFinding, NormalizedMetric, detect_binary, rel_posix_path, run_safe_cli


def parse_eslint_json(stdout: str, base_dir: str) -> list[NormalizedFinding]:
    if not stdout.strip():
        return []
    data = json.loads(stdout)
    findings: list[NormalizedFinding] = []
    for file_entry in data:
        fpath = rel_posix_path(base_dir, file_entry.get("filePath") or "")
        for msg in file_entry.get("messages") or []:
            rule_id = msg.get("ruleId") or "eslint-parse"
            sev = "medium" if msg.get("severity") == 2 else "low"
            line = msg.get("line")
            findings.append(
                NormalizedFinding(
                    title=f"{rule_id}: {msg.get('message', 'ESLint issue')}"[:280],
                    description=msg.get("message") or "",
                    severity=sev,
                    category="style",
                    source_type="static_analyzer",
                    source_tool="eslint",
                    rule_id=str(rule_id),
                    file_path=fpath,
                    line_number=line,
                    end_line=msg.get("endLine") or line,
                    recommended_fix="Resolve the ESLint rule violation.",
                    scope_key=(msg.get("message") or "")[:120],
                )
            )
    return findings


def run_eslint(workspace_dir: str, rel_files: list[str]) -> AnalyzerResult:
    binary = detect_binary("eslint")
    if not binary:
        return AnalyzerResult(tool_name="eslint", status="unavailable", error_detail="eslint CLI is not installed on host.")
    if not rel_files:
        return AnalyzerResult(tool_name="eslint", status="skipped", error_detail="No JavaScript/JSX files in scope.")
    try:
        # Strictly disable repo-supplied ESLint configs/plugins (--no-config-lookup)
        _, out, err, elapsed = run_safe_cli(
            [binary, "--no-config-lookup", "-f", "json", *rel_files],
            cwd=workspace_dir,
        )
        findings = parse_eslint_json(out, workspace_dir)
        return AnalyzerResult(tool_name="eslint", status="succeeded", duration_ms=elapsed, findings=findings)
    except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
        return AnalyzerResult(tool_name="eslint", status="failed", error_detail=str(exc)[:500])


def parse_semgrep_json(stdout: str, base_dir: str) -> list[NormalizedFinding]:
    if not stdout.strip():
        return []
    payload = json.loads(stdout)
    findings: list[NormalizedFinding] = []
    sev_map = {"ERROR": "high", "WARNING": "medium", "INFO": "low"}
    for item in payload.get("results") or []:
        extra = item.get("extra") or {}
        check_id = item.get("check_id") or "semgrep"
        msg = extra.get("message") or check_id
        sev = sev_map.get((extra.get("severity") or "WARNING").upper(), "medium")
        start = item.get("start") or {}
        end = item.get("end") or {}
        findings.append(
            NormalizedFinding(
                title=f"{check_id.split('.')[-1]}: {msg}"[:280],
                description=msg,
                severity=sev,
                category="security",
                source_type="security_scanner",
                source_tool="semgrep",
                rule_id=check_id[:120],
                file_path=rel_posix_path(base_dir, item.get("path") or ""),
                line_number=start.get("line"),
                end_line=end.get("line") or start.get("line"),
                evidence=(extra.get("lines") or "")[:400],
                recommended_fix=(extra.get("fix") or "Review and remediate the Semgrep security finding."),
                scope_key=f"{check_id[:80]}:{msg[:80]}",
            )
        )
    return findings


def run_semgrep(workspace_dir: str, rel_files: list[str]) -> AnalyzerResult:
    binary = detect_binary("semgrep")
    if not binary:
        return AnalyzerResult(tool_name="semgrep", status="unavailable", error_detail="semgrep CLI is not installed on host.")
    if not rel_files:
        return AnalyzerResult(tool_name="semgrep", status="skipped", error_detail="No supported files in scope.")
    try:
        _, out, err, elapsed = run_safe_cli(
            [binary, "--config", "auto", "--json", "--quiet", *rel_files],
            cwd=workspace_dir,
            timeout=90,
        )
        findings = parse_semgrep_json(out, workspace_dir)
        return AnalyzerResult(tool_name="semgrep", status="succeeded", duration_ms=elapsed, findings=findings)
    except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
        return AnalyzerResult(tool_name="semgrep", status="failed", error_detail=str(exc)[:500])


def fetch_sonarqube_metrics(project_key: str) -> AnalyzerResult:
    """Optional SonarQube Community Build adapter (reads existing project measures via REST)."""
    if not settings.SONARQUBE_URL or not settings.SONARQUBE_TOKEN:
        return AnalyzerResult(
            tool_name="sonarqube",
            status="not_configured",
            error_detail="SONARQUBE_URL and SONARQUBE_TOKEN are not configured.",
        )
    try:
        resp = requests.get(
            f"{settings.SONARQUBE_URL}/api/measures/component",
            params={
                "component": project_key,
                "metricKeys": "bugs,code_smells,duplicated_lines_density,sqale_index,ncloc",
            },
            auth=(settings.SONARQUBE_TOKEN, ""),
            timeout=15,
        )
        if resp.status_code != 200:
            return AnalyzerResult(
                tool_name="sonarqube",
                status="failed",
                error_detail=f"SonarQube returned HTTP {resp.status_code}.",
            )
        measures = ((resp.json().get("component") or {}).get("measures")) or []
        key_map = {
            "code_smells": ("code_smells", "count"),
            "duplicated_lines_density": ("duplication_pct", "%"),
            "sqale_index": ("technical_debt_minutes", "min"),
            "ncloc": ("lines_of_code", "lines"),
        }
        metrics: list[NormalizedMetric] = []
        for m in measures:
            k = m.get("metric")
            if k in key_map and m.get("value") is not None:
                m_type, unit = key_map[k]
                metrics.append(
                    NormalizedMetric(
                        metric_type=m_type,
                        value=float(m["value"]),
                        unit=unit,
                        source_tool="sonarqube",
                    )
                )
        return AnalyzerResult(tool_name="sonarqube", status="succeeded", metrics=metrics)
    except (requests.RequestException, ValueError) as exc:
        return AnalyzerResult(tool_name="sonarqube", status="failed", error_detail=str(exc)[:300])
