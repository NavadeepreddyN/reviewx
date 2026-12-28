from django.db.models import Avg, Count, Q
from django.db.models.functions import TruncDate
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analysis.models import AnalysisRun
from apps.code_quality.models import QualityMetric
from apps.findings.models import Finding
from apps.organizations.models import OrganizationMember
from apps.organizations.permissions import OrgScopedAPIViewMixin
from apps.pull_requests.models import PullRequest
from apps.repositories.models import Repository
from apps.security.models import SecurityVulnerability


class DashboardOverviewView(OrgScopedAPIViewMixin, APIView):
    """Real PostgreSQL-backed engineering dashboard KPIs and recent history (zero fake metrics)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)

        repo_count = Repository.objects.filter(organization=org).count()
        runs_qs = AnalysisRun.objects.select_related("repository", "pull_request").filter(organization=org)
        reviewed_pr_count = (
            runs_qs.exclude(pull_request__isnull=True)
            .filter(status__in=[AnalysisRun.STATUS_COMPLETED, AnalysisRun.STATUS_PARTIAL])
            .values("pull_request_id")
            .distinct()
            .count()
        )
        terminal_runs = runs_qs.filter(
            status__in=[AnalysisRun.STATUS_COMPLETED, AnalysisRun.STATUS_PARTIAL, AnalysisRun.STATUS_FAILED]
        )
        total_terminal = terminal_runs.count()
        successful_runs = terminal_runs.filter(
            status__in=[AnalysisRun.STATUS_COMPLETED, AnalysisRun.STATUS_PARTIAL]
        ).count()
        success_rate = round((successful_runs / total_terminal) * 100, 1) if total_terminal > 0 else None

        open_findings_qs = Finding.objects.filter(
            organization=org, status__in=[Finding.STATUS_OPEN, Finding.STATUS_IN_PROGRESS]
        )
        open_findings_count = open_findings_qs.count()
        crit_high_count = open_findings_qs.filter(severity__in=[Finding.SEVERITY_CRITICAL, Finding.SEVERITY_HIGH]).count()

        recent_runs = [
            {
                "id": str(r.id),
                "repository_name": r.repository.full_name,
                "repository_id": str(r.repository_id),
                "pull_request_number": r.pull_request.number if r.pull_request else None,
                "status": r.status,
                "risk_score": r.risk_score,
                "findings_count": (r.summary_metrics or {}).get("total_findings", 0),
                "created_at": r.created_at.isoformat(),
            }
            for r in runs_qs.order_by("-created_at")[:8]
        ]

        quality_trend = [
            {"date": str(row["day"]), "value": round(row["avg_val"], 2)}
            for row in QualityMetric.objects.filter(
                organization=org, metric_type=QualityMetric.METRIC_MI
            )
            .annotate(day=TruncDate("measured_at"))
            .values("day")
            .annotate(avg_val=Avg("value"))
            .order_by("day")[:30]
            if row["day"] is not None and row["avg_val"] is not None
        ]

        security_trend = [
            {"date": str(row["day"]), "value": row["count"]}
            for row in Finding.objects.filter(organization=org, source_type=Finding.SOURCE_SECURITY)
            .annotate(day=TruncDate("first_detected_at"))
            .values("day")
            .annotate(count=Count("id"))
            .order_by("day")[:30]
            if row["day"] is not None
        ]

        return Response(
            {
                "kpis": {
                    "connected_repositories": repo_count,
                    "pull_requests_reviewed": reviewed_pr_count,
                    "analysis_success_rate": success_rate,
                    "total_runs": runs_qs.count(),
                    "open_findings": open_findings_count,
                    "critical_high_findings": crit_high_count,
                },
                "recent_runs": recent_runs,
                "quality_trend": quality_trend,
                "security_trend": security_trend,
            }
        )


class EngineeringAnalyticsView(OrgScopedAPIViewMixin, APIView):
    """Comprehensive SQL-aggregated engineering analytics strictly from PostgreSQL state."""

    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        findings_qs = Finding.objects.filter(organization=org)

        severity_dist = list(findings_qs.values("severity").annotate(count=Count("id")).order_by("severity"))
        category_dist = list(findings_qs.values("category").annotate(count=Count("id")).order_by("-count"))
        source_dist = list(findings_qs.values("source_type").annotate(count=Count("id")).order_by("-count"))
        status_dist = list(findings_qs.values("status").annotate(count=Count("id")).order_by("status"))

        repo_comparisons = [
            {
                "id": str(r.id),
                "full_name": r.full_name,
                "primary_language": r.primary_language or "—",
                "pull_requests": r.pr_count,
                "analysis_runs": r.run_count,
                "open_findings": r.open_count,
                "critical_high": r.crit_high_count,
                "vulnerabilities": r.vuln_count,
            }
            for r in Repository.objects.filter(organization=org).annotate(
                pr_count=Count("pull_requests", distinct=True),
                run_count=Count("analysis_runs", distinct=True),
                open_count=Count(
                    "findings",
                    filter=Q(findings__status__in=[Finding.STATUS_OPEN, Finding.STATUS_IN_PROGRESS]),
                    distinct=True,
                ),
                crit_high_count=Count(
                    "findings",
                    filter=Q(
                        findings__status__in=[Finding.STATUS_OPEN, Finding.STATUS_IN_PROGRESS],
                        findings__severity__in=[Finding.SEVERITY_CRITICAL, Finding.SEVERITY_HIGH],
                    ),
                    distinct=True,
                ),
                vuln_count=Count("security_vulnerabilities", distinct=True),
            )
            .order_by("-open_count", "full_name")[:20]
        ]

        resolution_trends = [
            {"date": str(row["day"]), "resolved": row["count"]}
            for row in findings_qs.filter(resolved_at__isnull=False)
            .annotate(day=TruncDate("resolved_at"))
            .values("day")
            .annotate(count=Count("id"))
            .order_by("day")[:30]
            if row["day"] is not None
        ]

        quality_trends = [
            {"date": str(row["day"]), "maintainability": round(row["mi"], 2)}
            for row in QualityMetric.objects.filter(organization=org, metric_type=QualityMetric.METRIC_MI)
            .annotate(day=TruncDate("measured_at"))
            .values("day")
            .annotate(mi=Avg("value"))
            .order_by("day")[:30]
            if row["day"] is not None and row["mi"] is not None
        ]

        security_trends = [
            {"date": str(row["day"]), "findings": row["count"]}
            for row in findings_qs.filter(source_type=Finding.SOURCE_SECURITY)
            .annotate(day=TruncDate("first_detected_at"))
            .values("day")
            .annotate(count=Count("id"))
            .order_by("day")[:30]
            if row["day"] is not None
        ]

        top_authors = list(
            PullRequest.objects.filter(repository__organization=org)
            .exclude(author_login="")
            .values("author_login")
            .annotate(pull_requests=Count("id"))
            .order_by("-pull_requests")[:10]
        )

        return Response(
            {
                "totals": {
                    "findings": findings_qs.count(),
                    "repositories": Repository.objects.filter(organization=org).count(),
                    "pull_requests": PullRequest.objects.filter(repository__organization=org).count(),
                    "analysis_runs": AnalysisRun.objects.filter(organization=org).count(),
                    "vulnerabilities": SecurityVulnerability.objects.filter(organization=org).count(),
                },
                "severity_distribution": severity_dist,
                "category_distribution": category_dist,
                "source_distribution": source_dist,
                "status_distribution": status_dist,
                "repository_comparisons": repo_comparisons,
                "resolution_trends": resolution_trends,
                "quality_trends": quality_trends,
                "security_trends": security_trends,
                "top_authors": top_authors,
            }
        )
