from django.db.models import Count
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analysis.models import AnalysisRun
from apps.findings.models import Finding
from apps.organizations.models import OrganizationMember
from apps.organizations.permissions import OrgScopedAPIViewMixin
from .models import SecurityVulnerability


class SecurityVulnerabilitySerializer(serializers.ModelSerializer):
    repository_name = serializers.CharField(source="repository.full_name", read_only=True)

    class Meta:
        model = SecurityVulnerability
        fields = [
            "id",
            "repository_name",
            "ecosystem",
            "package_name",
            "installed_version",
            "fixed_version",
            "vuln_id",
            "severity",
            "cvss_score",
            "summary",
            "remediation",
            "references",
            "manifest_path",
            "source",
            "detected_at",
        ]


class SecurityOverviewView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        repo_id = (request.query_params.get("repo_id") or "").strip()

        sec_findings_qs = Finding.objects.filter(
            organization=org,
            source_type=Finding.SOURCE_SECURITY,
        )
        vulns_qs = SecurityVulnerability.objects.select_related("repository").filter(organization=org)
        runs_qs = AnalysisRun.objects.filter(organization=org)

        if repo_id:
            sec_findings_qs = sec_findings_qs.filter(repository_id=repo_id)
            vulns_qs = vulns_qs.filter(repository_id=repo_id)
            runs_qs = runs_qs.filter(repository_id=repo_id)

        severity_breakdown = dict(
            sec_findings_qs.filter(status__in=[Finding.STATUS_OPEN, Finding.STATUS_IN_PROGRESS])
            .values("severity")
            .annotate(c=Count("id"))
            .values_list("severity", "c")
        )
        latest_osv_run = runs_qs.exclude(osv_scan_status="not_applicable").order_by("-completed_at").first()

        return Response(
            {
                "summary": {
                    "open_security_findings": sec_findings_qs.filter(
                        status__in=[Finding.STATUS_OPEN, Finding.STATUS_IN_PROGRESS]
                    ).count(),
                    "dependency_vulnerabilities": vulns_qs.count(),
                    "critical_count": severity_breakdown.get("critical", 0),
                    "high_count": severity_breakdown.get("high", 0),
                    "latest_osv_scan_status": latest_osv_run.osv_scan_status if latest_osv_run else "never_scanned",
                    "latest_osv_scan_at": latest_osv_run.completed_at if latest_osv_run else None,
                },
                "severity_breakdown": severity_breakdown,
                "vulnerabilities": SecurityVulnerabilitySerializer(vulns_qs[:50], many=True).data,
            }
        )
