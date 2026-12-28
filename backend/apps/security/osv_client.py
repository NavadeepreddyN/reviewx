"""Google OSV API client for dependency vulnerability scanning (read-only HTTPS)."""
from dataclasses import dataclass, field
from datetime import timedelta
import logging
import requests
from django.utils import timezone
from .manifest_parsers import DependencyCoordinate

logger = logging.getLogger(__name__)

OSV_BATCH_URL = "https://api.osv.dev/v1/querybatch"
DEFAULT_TIMEOUT = 20
CACHE_TTL_HOURS = 12


@dataclass
class OSVVulnerabilityRecord:
    ecosystem: str
    package_name: str
    installed_version: str
    manifest_path: str
    vuln_id: str
    severity: str
    cvss_score: float | None
    fixed_version: str
    summary: str
    remediation: str
    references: list[str] = field(default_factory=list)


@dataclass
class OSVScanResult:
    status: str  # completed | failed | not_applicable
    scanned_count: int = 0
    vulnerabilities: list[OSVVulnerabilityRecord] = field(default_factory=list)
    error_detail: str = ""


def _extract_severity_and_cvss(vuln: dict) -> tuple[str, float | None]:
    db_specific = vuln.get("database_specific") or {}
    raw_sev = str(db_specific.get("severity") or "").lower()
    if raw_sev in ("critical", "high", "medium", "low"):
        return raw_sev, None
    if raw_sev == "moderate":
        return "medium", None

    for sev_entry in vuln.get("severity") or []:
        score_str = str(sev_entry.get("score") or "")
        if score_str.replace(".", "", 1).isdigit():
            score = float(score_str)
            if score >= 9.0:
                return "critical", score
            if score >= 7.0:
                return "high", score
            if score >= 4.0:
                return "medium", score
            return "low", score
    return "unknown", None


def _extract_fixed_version(vuln: dict, pkg_name: str) -> str:
    for affected in vuln.get("affected") or []:
        pkg = affected.get("package") or {}
        if pkg_name and pkg.get("name") and pkg["name"].lower() != pkg_name.lower():
            continue
        for rng in affected.get("ranges") or []:
            for ev in rng.get("events") or []:
                if ev.get("fixed"):
                    return str(ev["fixed"])
    return ""


def parse_osv_vuln_payload(coord: DependencyCoordinate, raw_vulns: list[dict]) -> list[OSVVulnerabilityRecord]:
    records: list[OSVVulnerabilityRecord] = []
    for vuln in raw_vulns or []:
        vuln_id = str(vuln.get("id") or "")
        if not vuln_id:
            continue
        sev, cvss = _extract_severity_and_cvss(vuln)
        fixed = _extract_fixed_version(vuln, coord.name)
        summary = str(vuln.get("summary") or vuln.get("details") or f"Advisory {vuln_id}")[:600]
        refs = [str(r.get("url")) for r in (vuln.get("references") or []) if isinstance(r, dict) and r.get("url")][:5]
        remediation = (
            f"Upgrade `{coord.name}` from `{coord.version}` to `{fixed}` or later."
            if fixed
            else f"Review advisory {vuln_id} and upgrade or replace `{coord.name}`."
        )
        records.append(
            OSVVulnerabilityRecord(
                ecosystem=coord.ecosystem,
                package_name=coord.name,
                installed_version=coord.version,
                manifest_path=coord.manifest_path,
                vuln_id=vuln_id,
                severity=sev,
                cvss_score=cvss,
                fixed_version=fixed,
                summary=summary,
                remediation=remediation,
                references=refs,
            )
        )
    return records


def query_osv_batch(
    coordinates: list[DependencyCoordinate],
    session: requests.Session | None = None,
    use_db_cache: bool = True,
) -> OSVScanResult:
    """Query Google OSV batch API for dependency coordinates. Never claims clean on error."""
    if not coordinates:
        return OSVScanResult(status="not_applicable", scanned_count=0)

    records: list[OSVVulnerabilityRecord] = []
    to_query: list[DependencyCoordinate] = []

    if use_db_cache:
        from .models import OSVAdvisoryCache

        now = timezone.now()
        for coord in coordinates:
            cached = OSVAdvisoryCache.objects.filter(
                ecosystem=coord.ecosystem,
                package_name=coord.name,
                version=coord.version,
                expires_at__gt=now,
            ).first()
            if cached:
                records.extend(parse_osv_vuln_payload(coord, cached.payload.get("vulns") or []))
            else:
                to_query.append(coord)
    else:
        to_query = list(coordinates)

    if to_query:
        http = session or requests.Session()
        queries = [
            {"package": {"ecosystem": c.ecosystem, "name": c.name}, "version": c.version}
            for c in to_query
        ]
        try:
            resp = http.post(OSV_BATCH_URL, json={"queries": queries}, timeout=DEFAULT_TIMEOUT)
            if resp.status_code != 200:
                return OSVScanResult(
                    status="failed",
                    scanned_count=len(coordinates) - len(to_query),
                    vulnerabilities=records,
                    error_detail=f"OSV API returned HTTP {resp.status_code}.",
                )
            results = resp.json().get("results") or []
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Google OSV API scan failed: %s", exc)
            return OSVScanResult(
                status="failed",
                scanned_count=len(coordinates) - len(to_query),
                vulnerabilities=records,
                error_detail=f"Google OSV API unreachable: {exc}",
            )

        for coord, result_entry in zip(to_query, results):
            raw_vulns = result_entry.get("vulns") or []
            if use_db_cache:
                from .models import OSVAdvisoryCache

                OSVAdvisoryCache.objects.update_or_create(
                    ecosystem=coord.ecosystem,
                    package_name=coord.name,
                    version=coord.version,
                    defaults={
                        "payload": {"vulns": raw_vulns},
                        "expires_at": timezone.now() + timedelta(hours=CACHE_TTL_HOURS),
                    },
                )
            records.extend(parse_osv_vuln_payload(coord, raw_vulns))

    return OSVScanResult(status="completed", scanned_count=len(coordinates), vulnerabilities=records)
