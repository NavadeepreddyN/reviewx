"""Secret-redacted prompt construction and anti-hallucination JSON validation for AI code review."""
import json
from analyzers.base import NormalizedFinding
from analyzers.secret_scanner import redact_secrets

SYSTEM_PROMPT = """You are ReviewX, a conservative senior software engineer performing advisory code review.
You complement deterministic static analyzers — never claim code is completely secure or bug-free.
Never fabricate vulnerabilities, evidence, or line numbers.
Respond ONLY with strict JSON matching this schema:
{
  "summary": "Concise 1-3 sentence technical overview of the changes.",
  "suggestions": [
    {
      "title": "Short actionable title",
      "description": "Clear explanation of the bug, maintainability issue, or optimization opportunity",
      "file_path": "Exact relative file path from the input",
      "start_line": 10,
      "end_line": 12,
      "severity": "critical|high|medium|low|info",
      "category": "bug|maintainability|performance|security|explanation",
      "evidence": "Brief quote of the relevant code from input",
      "remediation": "Concrete improvement suggestion"
    }
  ]
}
If you have no concrete grounded suggestions, return "suggestions": []."""

VALID_SEVERITIES = {"critical", "high", "medium", "low", "info"}
VALID_CATEGORIES = {"bug", "maintainability", "performance", "security", "explanation"}


def build_redacted_prompt(
    file_map: dict[str, str],
    verified_findings: list[NormalizedFinding],
    max_input_chars: int = 24000,
    max_files: int = 10,
) -> tuple[str, int, int]:
    """Build bounded, secret-redacted user prompt. Returns (prompt, files_included, redactions_applied)."""
    chunks: list[str] = []
    redactions = 0
    files_included = 0
    used_chars = 0

    if verified_findings:
        summary_lines = [
            f"- [{f.severity}] {f.source_tool} ({f.file_path}:{f.line_number or '?'}): {f.title}"
            for f in verified_findings[:25]
        ]
        header = "Verified static/security findings already detected (do not merely duplicate):\n" + "\n".join(summary_lines)
        redacted_header, rc = redact_secrets(header)
        redactions += rc
        chunks.append(redacted_header)
        used_chars += len(redacted_header)

    for rel_path, content in list(file_map.items()):
        if files_included >= max_files:
            break
        if not content:
            continue
        redacted_code, rc = redact_secrets(content)
        redactions += rc
        numbered = "\n".join(f"{idx}: {line}" for idx, line in enumerate(redacted_code.splitlines(), start=1))
        block = f"\n=== FILE: {rel_path} ===\n{numbered}\n"
        if used_chars + len(block) > max_input_chars:
            remaining = max_input_chars - used_chars
            if remaining < 300:
                break
            block = block[:remaining] + "\n... [truncated for context budget]\n"
        chunks.append(block)
        used_chars += len(block)
        files_included += 1

    return "\n".join(chunks), files_included, redactions


def validate_and_normalize_ai_response(
    raw_text: str,
    file_map: dict[str, str],
    provider: str,
) -> tuple[str, list[dict], list[NormalizedFinding]]:
    """
    Validate AI JSON output strictly against analyzed files and actual line bounds.
    Out-of-bounds line numbers are nulled out (location_verified=False) — never fabricated.
    """
    try:
        parsed = json.loads((raw_text or "").strip())
    except ValueError as exc:
        raise ValueError("AI provider did not return valid JSON.") from exc

    if not isinstance(parsed, dict):
        raise ValueError("AI JSON root must be an object.")

    summary = str(parsed.get("summary") or "").strip()[:2000]
    raw_suggestions = parsed.get("suggestions")
    if raw_suggestions is None:
        raw_suggestions = []
    if not isinstance(raw_suggestions, list):
        raise ValueError("AI JSON 'suggestions' field must be an array.")

    line_counts = {p: len((c or "").splitlines()) for p, c in file_map.items()}
    recommendations: list[dict] = []
    normalized: list[NormalizedFinding] = []

    for item in raw_suggestions[:25]:
        if not isinstance(item, dict):
            continue
        file_path = str(item.get("file_path") or "").replace("\\", "/").strip()
        if file_path not in line_counts:
            # Drop hallucinated file paths entirely
            continue

        title = str(item.get("title") or "").strip()[:260]
        description = str(item.get("description") or "").strip()[:2000]
        if not title or not description:
            continue

        sev = str(item.get("severity") or "info").strip().lower()
        if sev not in VALID_SEVERITIES:
            sev = "info"

        category = str(item.get("category") or "maintainability").strip().lower()
        if category not in VALID_CATEGORIES:
            category = "maintainability"

        max_lines = line_counts[file_path]
        start_line = item.get("start_line")
        end_line = item.get("end_line")
        location_verified = False

        if isinstance(start_line, int) and 1 <= start_line <= max_lines:
            location_verified = True
            if not (isinstance(end_line, int) and start_line <= end_line <= max_lines):
                end_line = start_line
        else:
            start_line = None
            end_line = None

        evidence, _ = redact_secrets(str(item.get("evidence") or "")[:400])
        remediation = str(item.get("remediation") or "")[:1000]

        recommendations.append(
            {
                "title": title,
                "description": description,
                "file_path": file_path,
                "start_line": start_line,
                "end_line": end_line,
                "location_verified": location_verified,
                "severity": sev,
                "category": category,
                "evidence": evidence,
                "remediation": remediation,
                "is_verified": False,
                "advisory_notice": "AI-generated suggestion — verify before acting.",
            }
        )
        normalized.append(
            NormalizedFinding(
                title=title,
                description=f"{description}\n\n[Advisory AI Suggestion — human verification required.]",
                severity=sev,
                category=category,
                source_type="ai_suggestion",
                source_tool=f"ai:{provider}",
                rule_id=f"AI-{category.upper()}",
                file_path=file_path,
                line_number=start_line,
                end_line=end_line,
                evidence=evidence,
                recommended_fix=remediation,
                scope_key=title[:120],
                is_verified=False,
                location_verified=location_verified,
            )
        )

    return summary, recommendations, normalized
