"""Safe, language-aware automated code analysis orchestrator (never executes repo code)."""
import logging
import os
from pathlib import Path
import tempfile
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from analyzers.base import AnalyzerResult, NormalizedFinding, NormalizedMetric
from analyzers.js_semgrep_runners import fetch_sonarqube_metrics, run_eslint, run_semgrep
from analyzers.python_runners import run_bandit, run_radon, run_ruff
from analyzers.secret_scanner import scan_files_for_secrets
from analyzers.web_static import run_web_static_analysis
from apps.audit.services import log_audit_event
from apps.code_quality.models import QualityMetric
from apps.findings.services import calculate_risk_breakdown, persist_normalized_findings
from apps.integrations.github_client import GitHubAPIError, GitHubClient
from apps.notifications.models import Notification
from apps.organizations.models import OrganizationMember
from apps.security.manifest_parsers import extract_dependencies_from_files
from apps.security.models import SecurityVulnerability
from apps.security.osv_client import query_osv_batch
from .models import AnalysisRun, ToolExecution

logger = logging.getLogger(__name__)


def _emit_org_notification(run: AnalysisRun, event_type: str, title: str, body: str) -> None:
    member_user_ids = OrganizationMember.objects.filter(organization=run.organization).values_list("user_id", flat=True)
    action_url = (
        f"/o/{run.organization.slug}/repositories/{run.repository_id}/pulls/{run.pull_request.number}"
        if run.pull_request
        else f"/o/{run.organization.slug}/repositories/{run.repository_id}"
    )
    Notification.objects.bulk_create(
        [
            Notification(
                organization=run.organization,
                recipient_id=uid,
                event_type=event_type,
                title=title[:200],
                body=body,
                entity_type="analysis_run",
                entity_id=str(run.id),
                action_url=action_url,
            )
            for uid in member_user_ids
        ]
    )


def _fetch_target_files(run: AnalysisRun) -> tuple[dict[str, str], list[str], str]:
    """Retrieve target file contents safely via GitHub REST API (PR changed files OR full default branch)."""
    repo = run.repository
    pr = run.pull_request
    if not repo.github_connection:
        return {}, [], "Repository has no linked GitHub connection."

    try:
        client = GitHubClient(repo.github_connection.get_token())
    except (GitHubAPIError, ValueError) as exc:
        return {}, [], str(exc)

    file_map: dict[str, str] = {}
    languages: set[str] = set()

    if pr:
        changed_qs = pr.changed_files.filter(head_sha=pr.head_sha) if pr.head_sha else pr.changed_files.all()
        changed_list = list(changed_qs.exclude(status="D")[: settings.ANALYSIS_MAX_FILES_PER_RUN])
        if not changed_list:
            return {}, [], ""
        ref = run.commit_sha or pr.head_sha or repo.default_branch
        for cf in changed_list:
            if cf.language and cf.language != "Other":
                languages.add(cf.language)
            try:
                content = client.get_file_content(
                    repo.full_name,
                    cf.file_path,
                    ref=ref,
                    max_bytes=settings.ANALYSIS_MAX_FILE_BYTES,
                )
                if content is not None:
                    file_map[cf.file_path] = content
            except GitHubAPIError as exc:
                logger.warning("Could not fetch %s@%s: %s", cf.file_path, ref[:7], exc.message)
        return file_map, sorted(languages), ""

    # Repository-level analysis (no PR required — scans default branch source & manifests)
    from apps.integrations.github_client import detect_language_from_path

    ref = run.commit_sha or repo.default_branch or "main"
    try:
        paths = client.list_repo_tree_paths(repo.full_name, ref=ref, max_items=settings.ANALYSIS_MAX_FILES_PER_RUN)
    except GitHubAPIError as exc:
        return {}, [], f"Unable to inspect repository branch '{ref}': {exc.message}"

    if not paths:
        return {}, [], f"No supported Python/JS source or dependency manifest files found on branch '{ref}'."

    for path in paths:
        lang = detect_language_from_path(path)
        if lang and lang != "Other":
            languages.add(lang)
        try:
            content = client.get_file_content(
                repo.full_name,
                path,
                ref=ref,
                max_bytes=settings.ANALYSIS_MAX_FILE_BYTES,
            )
            if content is not None:
                file_map[path] = content
        except GitHubAPIError as exc:
            logger.warning("Could not fetch %s@%s: %s", path, ref, exc.message)
    return file_map, sorted(languages), ""


def _materialize_temp_files(base_dir: str, file_map: dict[str, str]) -> list[str]:
    written: list[str] = []
    base = Path(base_dir).resolve()
    for rel_path, content in file_map.items():
        # Guard against path traversal in repository filenames
        candidate = (base / rel_path.lstrip("/")).resolve()
        if not str(candidate).startswith(str(base) + os.sep):
            continue
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_text(content, encoding="utf-8", errors="replace")
        written.append(rel_path.lstrip("/"))
    return written


def _publish_github_check(run: AnalysisRun, findings: list[NormalizedFinding]) -> None:
    repo = run.repository
    if not run.pull_request or not repo.github_connection or not run.commit_sha:
        run.github_check_status = "skipped"
        return
    try:
        client = GitHubClient(repo.github_connection.get_token())
        has_critical_high = any(f.severity in ("critical", "high") and f.is_verified for f in findings)
        conclusion = "action_required" if has_critical_high else "success"
        annotations = []
        level_map = {"critical": "failure", "high": "failure", "medium": "warning", "low": "notice", "info": "notice"}
        for f in findings:
            if not f.file_path or not f.line_number or not f.location_verified:
                continue
            annotations.append(
                {
                    "path": f.file_path,
                    "start_line": f.line_number,
                    "end_line": f.end_line or f.line_number,
                    "annotation_level": level_map.get(f.severity, "notice"),
                    "title": f"{f.source_tool}: {f.title}"[:250],
                    "message": (f.description or f.title)[:1000],
                }
            )
            if len(annotations) >= 50:
                break
        summary = (
            f"ReviewX completed analysis with status **{run.status}**.\n"
            f"- Verified findings: **{len([x for x in findings if x.is_verified])}**\n"
            f"- Risk score: **{run.risk_score}/100**\n"
            f"- OSV dependency scan: **{run.osv_scan_status}**"
        )
        check = client.create_check_run(
            full_name=repo.full_name,
            head_sha=run.commit_sha,
            name="ReviewX Code Analysis",
            conclusion=conclusion,
            title=f"ReviewX: {len(findings)} finding(s) detected",
            summary=summary,
            annotations=annotations,
        )
        run.github_check_run_id = check.get("id")
        run.github_check_status = "published"
    except (GitHubAPIError, ValueError) as exc:
        logger.warning("GitHub Check Run publish skipped for %s: %s", run.id, exc)
        run.github_check_status = "failed"


def execute_analysis_run(run_id: str) -> AnalysisRun:
    """Execute the full static/quality/OSV/optional-AI pipeline for an AnalysisRun."""
    run = AnalysisRun.objects.select_related("organization", "repository__github_connection", "pull_request").get(id=run_id)
    run.status = AnalysisRun.STATUS_RUNNING
    run.started_at = timezone.now()
    run.save(update_fields=["status", "started_at"])

    tool_results: list[AnalyzerResult] = []
    all_findings: list[NormalizedFinding] = []
    all_metrics: list[NormalizedMetric] = []

    file_map, languages, fetch_error = _fetch_target_files(run)
    run.languages_detected = languages
    if fetch_error and not file_map:
        run.status = AnalysisRun.STATUS_FAILED
        run.error_message = fetch_error
        run.completed_at = timezone.now()
        run.save(update_fields=["languages_detected", "status", "error_message", "completed_at"])
        _emit_org_notification(run, "analysis.failed", f"Analysis failed for {run.repository.full_name}", fetch_error)
        return run

    # 1. Always run deterministic in-memory secret scanner, web static quality/LOC checks & custom rules
    tool_results.append(scan_files_for_secrets(file_map))
    tool_results.append(run_web_static_analysis(file_map))
    try:
        from apps.custom_rules.evaluator import evaluate_org_custom_rules
        from apps.custom_rules.models import CustomRule

        enabled_rules = list(CustomRule.objects.filter(organization=run.organization, is_enabled=True))
        tool_results.append(evaluate_org_custom_rules(enabled_rules, file_map))
    except Exception as exc:
        logger.warning("Custom rules evaluation skipped: %s", exc)

    # 2. Run compatible static analyzers inside an ephemeral temp directory
    py_files = [p for p in file_map if p.lower().endswith((".py", ".pyi"))]
    js_files = [p for p in file_map if p.lower().endswith((".js", ".jsx", ".mjs", ".cjs"))]
    supported_semgrep = py_files + js_files

    with tempfile.TemporaryDirectory(prefix="reviewx_") as tmpdir:
        _materialize_temp_files(tmpdir, file_map)
        if py_files:
            tool_results.append(run_ruff(tmpdir, py_files))
            tool_results.append(run_bandit(tmpdir, py_files))
            tool_results.append(run_radon(tmpdir, py_files))
        if js_files:
            tool_results.append(run_eslint(tmpdir, js_files))
        if supported_semgrep:
            tool_results.append(run_semgrep(tmpdir, supported_semgrep))

    # 3. Optional SonarQube Community Build measures
    tool_results.append(fetch_sonarqube_metrics(run.repository.full_name.replace("/", "_")))

    for res in tool_results:
        all_findings.extend(res.findings)
        all_metrics.extend(res.metrics)

    # 4. Dependency vulnerability scanning via Google OSV API (pure static manifest parsing)
    coords = extract_dependencies_from_files(file_map)
    osv_result = query_osv_batch(coords, use_db_cache=True)
    run.osv_scan_status = osv_result.status
    for vuln in osv_result.vulnerabilities:
        all_findings.append(
            NormalizedFinding(
                title=f"{vuln.vuln_id}: {vuln.package_name}=={vuln.installed_version}",
                description=vuln.summary,
                severity=vuln.severity if vuln.severity in ("critical", "high", "medium", "low") else "medium",
                category="dependency",
                source_type="security_scanner",
                source_tool="osv",
                rule_id=vuln.vuln_id,
                file_path=vuln.manifest_path,
                line_number=None,
                evidence=f"ecosystem={vuln.ecosystem}, fixed_version={vuln.fixed_version or 'none'}",
                recommended_fix=vuln.remediation,
                scope_key=f"{vuln.package_name}:{vuln.installed_version}:{vuln.vuln_id}",
                location_verified=False,
            )
        )

    # 5. Optional AI-assisted review (never fails static analysis if disabled/429/timeout)
    try:
        from apps.integrations.ai.service import run_ai_review_for_analysis

        ai_findings = run_ai_review_for_analysis(run, file_map, all_findings)
        all_findings.extend(ai_findings)
    except Exception as exc:
        logger.warning("AI review step skipped due to unexpected error: %s", exc)

    # 6. Compute honest final status & transparent risk breakdown
    failed_or_missing = any(r.status in ("failed", "unavailable") for r in tool_results) or osv_result.status == "failed"
    any_succeeded = any(r.status == "succeeded" for r in tool_results) or osv_result.status == "completed"
    if not any_succeeded:
        run.status = AnalysisRun.STATUS_FAILED
    elif failed_or_missing:
        run.status = AnalysisRun.STATUS_PARTIAL
    else:
        run.status = AnalysisRun.STATUS_COMPLETED

    risk_score, risk_breakdown = calculate_risk_breakdown(all_findings)
    run.risk_score = risk_score
    run.risk_breakdown = risk_breakdown
    run.summary_metrics = {
        "files_analyzed": len(file_map),
        "total_findings": len(all_findings),
        "dependencies_scanned": osv_result.scanned_count,
        "vulnerabilities_found": len(osv_result.vulnerabilities),
    }

    with transaction.atomic():
        for res in tool_results:
            ToolExecution.objects.create(
                analysis_run=run,
                tool_name=res.tool_name,
                tool_version=res.tool_version,
                status=res.status,
                duration_ms=res.duration_ms,
                findings_count=len(res.findings),
                error_detail=res.error_detail,
            )
        saved_findings = persist_normalized_findings(run, all_findings)
        QualityMetric.objects.bulk_create(
            [
                QualityMetric(
                    organization=run.organization,
                    repository=run.repository,
                    analysis_run=run,
                    file_path=m.file_path[:500],
                    metric_type=m.metric_type,
                    value=m.value,
                    unit=m.unit,
                    source_tool=m.source_tool,
                    details=m.details,
                )
                for m in all_metrics
            ]
        )
        SecurityVulnerability.objects.bulk_create(
            [
                SecurityVulnerability(
                    organization=run.organization,
                    repository=run.repository,
                    analysis_run=run,
                    finding=saved_findings.get(f"osv:{v.vuln_id}:{v.manifest_path}:None"),
                    ecosystem=v.ecosystem,
                    package_name=v.package_name,
                    installed_version=v.installed_version,
                    fixed_version=v.fixed_version,
                    vuln_id=v.vuln_id,
                    severity=v.severity,
                    cvss_score=v.cvss_score,
                    summary=v.summary,
                    remediation=v.remediation,
                    references=v.references,
                    manifest_path=v.manifest_path,
                    source="osv",
                )
                for v in osv_result.vulnerabilities
            ]
        )

    _publish_github_check(run, all_findings)
    run.completed_at = timezone.now()
    run.save(
        update_fields=[
            "status",
            "languages_detected",
            "summary_metrics",
            "risk_score",
            "risk_breakdown",
            "osv_scan_status",
            "github_check_run_id",
            "github_check_status",
            "completed_at",
        ]
    )

    log_audit_event(
        action="analysis.completed" if run.status != AnalysisRun.STATUS_FAILED else "analysis.failed",
        organization=run.organization,
        actor_type="system",
        target_type="analysis_run",
        target_id=str(run.id),
        metadata={"status": run.status, "findings": len(all_findings), "risk_score": risk_score},
    )
    _emit_org_notification(
        run,
        "analysis.completed" if run.status != AnalysisRun.STATUS_FAILED else "analysis.failed",
        f"Analysis {run.status.replace('_', ' ')}: {run.repository.full_name}",
        f"{len(all_findings)} finding(s) detected across {len(file_map)} file(s). Risk score: {risk_score}/100.",
    )
    crit_count = sum(1 for f in all_findings if f.severity == "critical" and f.is_verified)
    if crit_count > 0:
        _emit_org_notification(
            run,
            "finding.critical",
            f"{crit_count} critical finding(s) in {run.repository.full_name}",
            "Immediate review recommended for verified critical findings.",
        )
    high_vulns = sum(1 for v in osv_result.vulnerabilities if v.severity in ("critical", "high"))
    if high_vulns > 0:
        _emit_org_notification(
            run,
            "vulnerability.high",
            f"{high_vulns} high/critical dependency vulnerability(ies) in {run.repository.full_name}",
            "Detected via Google OSV API. Review remediation upgrades in Security Intelligence.",
        )
    return run
