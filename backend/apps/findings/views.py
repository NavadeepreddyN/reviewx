from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit_event
from apps.organizations.models import OrganizationMember
from apps.organizations.permissions import OrgScopedAPIViewMixin
from config.pagination import StandardResultsSetPagination
from .models import Finding
from .serializers import FindingDetailSerializer, FindingSerializer, FindingUpdateSerializer


class FindingListView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        qs = (
            Finding.objects.select_related("repository", "assigned_to")
            .filter(organization=org)
            .annotate(occurrence_count=Count("occurrences"))
        )

        for param, field in (
            ("status", "status"),
            ("severity", "severity"),
            ("category", "category"),
            ("source_type", "source_type"),
            ("source_tool", "source_tool"),
            ("repo_id", "repository_id"),
        ):
            val = (request.query_params.get(param) or "").strip()
            if val:
                qs = qs.filter(**{field: val})

        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(title__icontains=search)
                | Q(file_path__icontains=search)
                | Q(rule_id__icontains=search)
                | Q(description__icontains=search)
            )

        paginator = StandardResultsSetPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(FindingSerializer(page, many=True).data)


class FindingDetailView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug, finding_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        finding = get_object_or_404(
            Finding.objects.select_related("repository", "assigned_to")
            .prefetch_related("occurrences__pull_request")
            .annotate(occurrence_count=Count("occurrences")),
            id=finding_id,
            organization=org,
        )
        return Response(FindingDetailSerializer(finding).data)

    def patch(self, request, org_slug, finding_id):
        org, membership = self.get_org_context(request, org_slug, OrganizationMember.ROLE_REVIEWER)
        finding = get_object_or_404(Finding, id=finding_id, organization=org)
        serializer = FindingUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        update_fields = ["updated_at"]
        old_status = finding.status
        if "status" in serializer.validated_data:
            new_status = serializer.validated_data["status"]
            if new_status == Finding.STATUS_IGNORED and membership.role not in (
                OrganizationMember.ROLE_OWNER,
                OrganizationMember.ROLE_ADMIN,
                OrganizationMember.ROLE_REVIEWER,
            ):
                return Response(
                    {"error": {"code": "permission_denied", "message": "Only Reviewers, Admins, or Owners can ignore findings.", "details": None}},
                    status=status.HTTP_403_FORBIDDEN,
                )
            finding.status = new_status
            finding.status_reason = serializer.validated_data.get("status_reason", "")
            update_fields.extend(["status", "status_reason"])
            if new_status == Finding.STATUS_RESOLVED:
                finding.resolved_at = timezone.now()
                update_fields.append("resolved_at")
            elif old_status == Finding.STATUS_RESOLVED and new_status != Finding.STATUS_RESOLVED:
                finding.resolved_at = None
                update_fields.append("resolved_at")

        if "assigned_to" in serializer.validated_data:
            assignee_id = serializer.validated_data["assigned_to"]
            if assignee_id is None:
                finding.assigned_to = None
            else:
                member = OrganizationMember.objects.select_related("user").filter(
                    organization=org, user_id=assignee_id
                ).first()
                if not member:
                    return Response(
                        {"error": {"code": "invalid_assignee", "message": "Assigned user must belong to this organization.", "details": None}},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                finding.assigned_to = member.user
            update_fields.append("assigned_to")

        finding.save(update_fields=update_fields)
        log_audit_event(
            action="finding.updated",
            organization=org,
            actor=request.user,
            target_type="finding",
            target_id=str(finding.id),
            metadata={"old_status": old_status, "new_status": finding.status, "title": finding.title[:80]},
            request=request,
        )
        finding.occurrence_count = finding.occurrences.count()
        return Response(FindingDetailSerializer(finding).data)
