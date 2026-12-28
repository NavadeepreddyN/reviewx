"""Python static analyzers: Ruff (lint), Bandit (security), Radon (complexity & maintainability)."""
import json
import subprocess
from .base import AnalyzerResult, NormalizedFinding, NormalizedMetric, detect_binary, rel_posix_path, run_safe_cli


def parse_ruff_json(stdout: str, base_dir: str) -> list[NormalizedFinding]:
    if not stdout.strip():
        return []
    data = json.loads(stdout)
    findings: list[NormalizedFinding] = []
    for item in data:
        code = item.get("code") or "RUFF"
        message = item.get("message") or "Linting issue"
        loc = item.get("location") or {}
        end_loc = item.get("end_location") or {}
        line = loc.get("row")
        end_line = end_loc.get("row") or line
        severity = "high" if str(code).startswith(("S", "F82")) else "medium" if str(code).startswith(("F", "E9", "B")) else "low"
        fix = item.get("fix") or {}
        findings.append(
            NormalizedFinding(
                title=f"{code}: {message}"[:280],
                description=message,
                severity=severity,
                category="security" if str(code).startswith("S") else "style",
                source_type="security_scanner" if str(code).startswith("S") else "static_analyzer",
                source_tool="ruff",
                rule_id=str(code),
                file_path=rel_posix_path(base_dir, item.get("filename") or ""),
                line_number=line,
                end_line=end_line,
                evidence=(fix.get("message") or ""),
                recommended_fix=(fix.get("message") or "Review and resolve the Ruff lint violation."),
                scope_key=message[:120],
            )
        )
    return findings


def run_ruff(workspace_dir: str, rel_files: list[str]) -> AnalyzerResult:
    binary = detect_binary("ruff")
    if not binary:
        return AnalyzerResult(tool_name="ruff", status="unavailable", error_detail="ruff CLI is not installed on host.")
    if not rel_files:
        return AnalyzerResult(tool_name="ruff", status="skipped", error_detail="No Python files in scope.")
    try:
        rc, out, err, elapsed = run_safe_cli([binary, "check", "--output-format", "json", "--no-fix", *rel_files], cwd=workspace_dir)
        findings = parse_ruff_json(out, workspace_dir)
        return AnalyzerResult(tool_name="ruff", status="succeeded", duration_ms=elapsed, findings=findings)
    except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
        return AnalyzerResult(tool_name="ruff", status="failed", error_detail=str(exc)[:500])


def parse_bandit_json(stdout: str, base_dir: str) -> list[NormalizedFinding]:
    if not stdout.strip():
        return []
    payload = json.loads(stdout)
    findings: list[NormalizedFinding] = []
    for item in payload.get("results") or []:
        sev = (item.get("issue_severity") or "MEDIUM").lower()
        if sev not in ("critical", "high", "medium", "low"):
            sev = "medium"
        test_id = item.get("test_id") or "B000"
        text = item.get("issue_text") or "Security issue"
        cwe = (item.get("issue_cwe") or {}).get("id")
        line = item.get("line_number")
        findings.append(
            NormalizedFinding(
                title=f"{test_id}: {text}"[:280],
                description=f"{text}" + (f" (CWE-{cwe})" if cwe else ""),
                severity=sev,
                category="security",
                source_type="security_scanner",
                source_tool="bandit",
                rule_id=test_id,
                file_path=rel_posix_path(base_dir, item.get("filename") or ""),
                line_number=line,
                end_line=line,
                evidence=(item.get("code") or "")[:400],
                recommended_fix=item.get("more_info") or "Address the Bandit security finding.",
                scope_key=f"{test_id}:{text[:100]}",
            )
        )
    return findings


def run_bandit(workspace_dir: str, rel_files: list[str]) -> AnalyzerResult:
    binary = detect_binary("bandit")
    if not binary:
        return AnalyzerResult(tool_name="bandit", status="unavailable", error_detail="bandit CLI is not installed on host.")
    if not rel_files:
        return AnalyzerResult(tool_name="bandit", status="skipped", error_detail="No Python files in scope.")
    try:
        _, out, err, elapsed = run_safe_cli([binary, "-f", "json", "-q", *rel_files], cwd=workspace_dir)
        findings = parse_bandit_json(out, workspace_dir)
        return AnalyzerResult(tool_name="bandit", status="succeeded", duration_ms=elapsed, findings=findings)
    except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
        return AnalyzerResult(tool_name="bandit", status="failed", error_detail=str(exc)[:500])


def parse_radon_cc_json(stdout: str, base_dir: str) -> tuple[list[NormalizedMetric], list[NormalizedFinding]]:
    if not stdout.strip():
        return [], []
    data = json.loads(stdout)
    metrics: list[NormalizedMetric] = []
    findings: list[NormalizedFinding] = []
    for raw_path, blocks in data.items():
        if not isinstance(blocks, list) or not blocks:
            continue
        fpath = rel_posix_path(base_dir, raw_path)
        complexities = [b.get("complexity", 0) for b in blocks if isinstance(b, dict)]
        avg_cc = round(sum(complexities) / len(complexities), 2) if complexities else 0.0
        max_cc = max(complexities) if complexities else 0
        metrics.append(
            NormalizedMetric(
                metric_type="cyclomatic_complexity",
                value=float(avg_cc),
                source_tool="radon",
                file_path=fpath,
                unit="avg",
                details={"max_complexity": max_cc, "blocks_analyzed": len(complexities)},
            )
        )
        for block in blocks:
            cc = int(block.get("complexity") or 0)
            if cc >= 11:
                sev = "high" if cc >= 21 else "medium"
                name = block.get("name") or "symbol"
                line = block.get("lineno")
                findings.append(
                    NormalizedFinding(
                        title=f"High cyclomatic complexity ({cc}) in `{name}`",
                        description=f"`{name}` has cyclomatic complexity {cc} (rank {block.get('rank', '?')}), increasing defect risk and maintenance cost.",
                        severity=sev,
                        category="complexity",
                        source_type="static_analyzer",
                        source_tool="radon",
                        rule_id="RADON-CC",
                        file_path=fpath,
                        line_number=line,
                        end_line=block.get("endline") or line,
                        evidence=f"complexity={cc}, rank={block.get('rank', '?')}",
                        recommended_fix="Refactor into smaller cohesive helper functions to reduce branching depth.",
                        scope_key=name,
                    )
                )
    return metrics, findings


def parse_radon_mi_json(stdout: str, base_dir: str) -> list[NormalizedMetric]:
    if not stdout.strip():
        return []
    data = json.loads(stdout)
    metrics: list[NormalizedMetric] = []
    for raw_path, info in data.items():
        if isinstance(info, dict) and "mi" in info:
            metrics.append(
                NormalizedMetric(
                    metric_type="maintainability_index",
                    value=round(float(info["mi"]), 2),
                    source_tool="radon",
                    file_path=rel_posix_path(base_dir, raw_path),
                    unit="score",
                    details={"rank": info.get("rank", "")},
                )
            )
    return metrics


def run_radon(workspace_dir: str, rel_files: list[str]) -> AnalyzerResult:
    binary = detect_binary("radon")
    if not binary:
        return AnalyzerResult(tool_name="radon", status="unavailable", error_detail="radon CLI is not installed on host.")
    if not rel_files:
        return AnalyzerResult(tool_name="radon", status="skipped", error_detail="No Python files in scope.")
    try:
        _, cc_out, _, elapsed_cc = run_safe_cli([binary, "cc", "-j", *rel_files], cwd=workspace_dir)
        _, mi_out, _, elapsed_mi = run_safe_cli([binary, "mi", "-j", *rel_files], cwd=workspace_dir)
        cc_metrics, cc_findings = parse_radon_cc_json(cc_out, workspace_dir)
        mi_metrics = parse_radon_mi_json(mi_out, workspace_dir)
        return AnalyzerResult(
            tool_name="radon",
            status="succeeded",
            duration_ms=elapsed_cc + elapsed_mi,
            findings=cc_findings,
            metrics=cc_metrics + mi_metrics,
        )
    except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
        return AnalyzerResult(tool_name="radon", status="failed", error_detail=str(exc)[:500])
