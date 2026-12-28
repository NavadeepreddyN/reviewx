from django.db.models import Avg, Max, Sum
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.findings.models import Finding
from apps.organizations.models import OrganizationMember
from apps.organizations.permissions import OrgScopedAPIViewMixin
from .models import QualityMetric


class QualityMetricSerializer(serializers.ModelSerializer):
    repository_name = serializers.CharField(source="repository.full_name", read_only=True)

    class Meta:
        model = QualityMetric
        fields = ["id", "repository_name", "file_path", "metric_type", "value", "unit", "source_tool", "details", "measured_at"]


class CodeQualitySummaryView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        repo_id = (request.query_params.get("repo_id") or "").strip()
        metrics_qs = QualityMetric.objects.select_related("repository").filter(organization=org)
        findings_qs = Finding.objects.filter(
            organization=org,
            status__in=[Finding.STATUS_OPEN, Finding.STATUS_IN_PROGRESS],
            category__in=["style", "complexity", "maintainability", "bug"],
        )
        if repo_id:
            metrics_qs = metrics_qs.filter(repository_id=repo_id)
            findings_qs = findings_qs.filter(repository_id=repo_id)

        cc_agg = metrics_qs.filter(metric_type=QualityMetric.METRIC_CC).aggregate(avg=Avg("value"), max=Max("value"))
        mi_agg = metrics_qs.filter(metric_type=QualityMetric.METRIC_MI).aggregate(avg=Avg("value"))
        dup_agg = metrics_qs.filter(metric_type=QualityMetric.METRIC_DUPLICATION).aggregate(avg=Avg("value"))
        debt_agg = metrics_qs.filter(metric_type=QualityMetric.METRIC_DEBT).aggregate(avg=Avg("value"))
        loc_agg = metrics_qs.filter(metric_type=QualityMetric.METRIC_LOC).aggregate(total=Sum("value"))

        hotspots = metrics_qs.filter(metric_type=QualityMetric.METRIC_CC).order_by("-value")[:15]
        file_sizes = metrics_qs.filter(metric_type=QualityMetric.METRIC_LOC).order_by("-value")[:20]
        recent_metrics = metrics_qs.order_by("-measured_at")[:30]

        return Response(
            {
                "summary": {
                    "avg_cyclomatic_complexity": round(cc_agg["avg"], 2) if cc_agg["avg"] is not None else None,
                    "max_cyclomatic_complexity": round(cc_agg["max"], 2) if cc_agg["max"] is not None else None,
                    "avg_maintainability_index": round(mi_agg["avg"], 2) if mi_agg["avg"] is not None else None,
                    "avg_duplication_pct": round(dup_agg["avg"], 2) if dup_agg["avg"] is not None else None,
                    "avg_technical_debt_minutes": round(debt_agg["avg"], 1) if debt_agg["avg"] is not None else None,
                    "total_lines_of_code": int(loc_agg["total"]) if loc_agg["total"] is not None else None,
                    "open_quality_findings": findings_qs.count(),
                    "metrics_recorded": metrics_qs.count(),
                },
                "complexity_hotspots": QualityMetricSerializer(hotspots, many=True).data,
                "file_metrics": QualityMetricSerializer(file_sizes, many=True).data,
                "recent_metrics": QualityMetricSerializer(recent_metrics, many=True).data,
            }
        )
