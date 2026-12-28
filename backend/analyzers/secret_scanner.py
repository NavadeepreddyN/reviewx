"""Deterministic secret-pattern detector (redacts values before storing evidence)."""
import re
import time
from .base import AnalyzerResult, NormalizedFinding

SECRET_PATTERNS = [
    ("aws_access_key", "AWS Access Key ID detected", "critical", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", "GitHub personal access token detected", "critical", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("private_key", "Private cryptographic key header detected", "critical", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
    ("openai_groq_key", "API key pattern detected", "high", re.compile(r"\b(?:sk|gsk)_[A-Za-z0-9_-]{24,}\b")),
    ("generic_jwt", "Hardcoded JWT token detected", "medium", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
]


def redact_secrets(text: str) -> tuple[str, int]:
    """Redact known secret patterns from text (used before AI egress & evidence storage)."""
    if not text:
        return "", 0
    total = 0
    cleaned = text
    for _, _, _, pattern in SECRET_PATTERNS:
        cleaned, count = pattern.subn("[REDACTED_SECRET]", cleaned)
        total += count
    return cleaned, total


def scan_files_for_secrets(file_map: dict[str, str]) -> AnalyzerResult:
    """Scan retrieved file contents purely in memory without writing secrets to findings."""
    start = time.monotonic()
    findings: list[NormalizedFinding] = []
    for file_path, content in file_map.items():
        if not content:
            continue
        for line_idx, line in enumerate(content.splitlines(), start=1):
            for rule_id, title, severity, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    redacted_line, _ = redact_secrets(line.strip())
                    findings.append(
                        NormalizedFinding(
                            title=title,
                            description=(
                                f"A pattern matching `{rule_id}` appears hardcoded in source control. "
                                "Rotate the credential immediately and move it to environment configuration."
                            ),
                            severity=severity,
                            category="secret",
                            source_type="security_scanner",
                            source_tool="secret_scanner",
                            rule_id=rule_id,
                            file_path=file_path,
                            line_number=line_idx,
                            end_line=line_idx,
                            evidence=redacted_line[:240],
                            recommended_fix="Revoke and rotate this credential, then load it via environment variables.",
                            scope_key=f"{rule_id}:{redacted_line[:80]}",
                        )
                    )
    return AnalyzerResult(
        tool_name="secret_scanner",
        status="succeeded",
        tool_version="1.0",
        duration_ms=int((time.monotonic() - start) * 1000),
        findings=findings,
    )
