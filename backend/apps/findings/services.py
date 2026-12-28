"""Revision-aware finding deduplication, fingerprinting, and transparent risk scoring."""
import hashlib
import re
from django.db import transaction
from django.utils import timezone
from analyzers.base import NormalizedFinding
from .models import Finding, FindingOccurrence

_WHITESPACE_RE = re.compile(r"\s+")

SEVERITY_WEIGHTS = {
    "critical": 25,
    "high": 10,
    "medium": 4,
    "low": 1,
    "info": 0,
}


def compute_finding_fingerprint(
    repository_id: str,
    source_type: str,
    source_tool: str,
    rule_id: str,
    file_path: str,
    scope_key: str = "",
) -> str:
    """
    Deterministic revision-aware fingerprint resilient to line-number shifts.
    Includes source_type so advisory AI suggestions never collide with verified scanner findings.
    """
    norm_scope = _WHITESPACE_RE.sub(" ", (scope_key or "").strip().lower())
    raw = "|".join(
        [
            str(repository_id).strip().lower(),
            (source_type or "").strip().lower(),
            (source_tool or "").strip().lower(),
            (rule_id or "").strip().lower(),
            (file_path or "").replace("\\", "/").strip().lower(),
            norm_scope,
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def calculate_risk_breakdown(findings: list[NormalizedFinding]) -> tuple[int, dict]:
    """
    Transparent deterministic risk indicator (0-100 cap).
    Advisory AI suggestions contribute 0 to confirmed risk score and are counted separately.
    """
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
    ai_advisory_count = 0
    for f in findings:
        if f.source_type == "ai_suggestion" and not f.is_verified:
            ai_advisory_count += 1
            continue
        sev = f.severity if f.severity in counts else "info"
        counts[sev] += 1

    raw_score = sum(counts[sev] * SEVERITY_WEIGHTS[sev] for sev in counts)
    capped = min(raw_score, 100)
    return capped, {
        "formula": "min(100, critical*25 + high*10 + medium*4 + low*1)",
        "verified_counts": counts,
        "ai_advisory_count": ai_advisory_count,
        "raw_weighted_score": raw_score,
        "capped_score": capped,
    }


@transaction.atomic
def persist_normalized_findings(analysis_run, normalized: list[NormalizedFinding]) -> dict[str, Finding]:
    """Upsert deduplicated Findings and append immutable FindingOccurrence records."""
    now = timezone.now()
    repo = analysis_run.repository
    org = analysis_run.organization
    pr = analysis_run.pull_request
    saved_by_key: dict[str, Finding] = {}

    for item in normalized:
        fp = compute_finding_fingerprint(
            repository_id=str(repo.id),
            source_type=item.source_type,
            source_tool=item.source_tool,
            rule_id=item.rule_id or item.category,
            file_path=item.file_path,
            scope_key=item.scope_key or item.title,
        )
        finding, created = Finding.objects.get_or_create(
            repository=repo,
            fingerprint=fp,
            defaults={
                "organization": org,
                "title": item.title[:300],
                "description": item.description,
                "severity": item.severity if item.severity in SEVERITY_WEIGHTS else "medium",
                "category": item.category[:80],
                "source_type": item.source_type,
                "source_tool": item.source_tool[:60],
                "rule_id": item.rule_id[:120],
                "file_path": item.file_path[:500],
                "line_number": item.line_number,
                "end_line": item.end_line,
                "location_verified": item.location_verified,
                "evidence": item.evidence,
                "recommended_fix": item.recommended_fix,
                "status": Finding.STATUS_OPEN,
                "is_verified": item.is_verified,
            },
        )
        if not created:
            finding.last_detected_at = now
            finding.line_number = item.line_number
            finding.end_line = item.end_line
            finding.location_verified = item.location_verified
            finding.evidence = item.evidence or finding.evidence
            update_fields = ["last_detected_at", "line_number", "end_line", "location_verified", "evidence", "updated_at"]
            # Reopen resolved findings that reappear; preserve ignored findings.
            if finding.status == Finding.STATUS_RESOLVED:
                finding.status = Finding.STATUS_OPEN
                finding.resolved_at = None
                update_fields.extend(["status", "resolved_at"])
            finding.save(update_fields=update_fields)

        snippet_hash = hashlib.sha256((item.evidence or item.title).encode("utf-8")).hexdigest()
        FindingOccurrence.objects.create(
            finding=finding,
            analysis_run=analysis_run,
            pull_request=pr,
            commit_sha=analysis_run.commit_sha,
            file_path=item.file_path[:500],
            line_number=item.line_number,
            end_line=item.end_line,
            snippet_hash=snippet_hash,
            location_verified=item.location_verified,
        )
        saved_by_key[f"{item.source_tool}:{item.rule_id}:{item.file_path}:{item.line_number}"] = finding
    return saved_by_key
