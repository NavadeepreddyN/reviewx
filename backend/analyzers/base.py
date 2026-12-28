"""Shared data contracts and hardened subprocess helpers for ReviewX static analyzers."""
from dataclasses import dataclass, field
import os
import shutil
import subprocess
import time


@dataclass
class NormalizedFinding:
    title: str
    description: str
    severity: str  # critical | high | medium | low | info
    category: str  # security | bug | maintainability | style | complexity | secret | dependency
    source_type: str  # static_analyzer | security_scanner | ai_suggestion | custom_rule
    source_tool: str
    rule_id: str = ""
    file_path: str = ""
    line_number: int | None = None
    end_line: int | None = None
    evidence: str = ""
    recommended_fix: str = ""
    scope_key: str = ""
    is_verified: bool = True
    location_verified: bool = True


@dataclass
class NormalizedMetric:
    metric_type: str
    value: float
    source_tool: str
    file_path: str = ""
    unit: str = ""
    details: dict = field(default_factory=dict)


@dataclass
class AnalyzerResult:
    tool_name: str
    status: str  # succeeded | failed | unavailable | skipped | not_configured
    tool_version: str = ""
    duration_ms: int = 0
    findings: list[NormalizedFinding] = field(default_factory=list)
    metrics: list[NormalizedMetric] = field(default_factory=list)
    error_detail: str = ""


def minimal_env() -> dict[str, str]:
    """Strip Django secrets, DB passwords, GitHub tokens, and AI keys before spawning CLI tools."""
    allowed = ("PATH", "PATHEXT", "SYSTEMROOT", "TEMP", "TMP", "HOME", "USERPROFILE", "LANG", "LC_ALL")
    return {k: v for k, v in os.environ.items() if k.upper() in allowed}


def run_safe_cli(cmd: list[str], cwd: str, timeout: int = 45) -> tuple[int, str, str, int]:
    """Execute an allowlisted CLI tool without shell=True and with strict timeout."""
    start = time.monotonic()
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        env=minimal_env(),
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    elapsed_ms = int((time.monotonic() - start) * 1000)
    return proc.returncode, proc.stdout or "", proc.stderr or "", elapsed_ms


def detect_binary(name: str) -> str | None:
    """Resolve CLI binary on PATH first, then alongside sys.executable (inside active virtualenv)."""
    found = shutil.which(name)
    if found:
        return found
    import sys
    from pathlib import Path

    scripts_dir = Path(sys.executable).resolve().parent
    for candidate_name in (f"{name}.exe", name):
        candidate = scripts_dir / candidate_name
        if candidate.is_file():
            return str(candidate)
    return None


def rel_posix_path(base_dir: str, raw_path: str) -> str:
    if not raw_path:
        return ""
    norm = raw_path.replace("\\", "/")
    base_norm = base_dir.replace("\\", "/").rstrip("/") + "/"
    if norm.lower().startswith(base_norm.lower()):
        norm = norm[len(base_norm):]
    return norm.lstrip("./")
