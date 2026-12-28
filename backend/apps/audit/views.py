from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from config.pagination import StandardResultsSetPagination
from apps.organizations.models import OrganizationMember
from apps.organizations.permissions import OrgScopedAPIViewMixin
from .models import AuditEvent
from .serializers import AuditEventSerializer


class AuditEventListView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        qs = AuditEvent.objects.select_related("actor").filter(organization=org)

        action = request.query_params.get("action")
        if action:
            qs = qs.filter(action__icontains=action.strip())

        target_type = request.query_params.get("target_type")
        if target_type:
            qs = qs.filter(target_type=target_type.strip())

        paginator = StandardResultsSetPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(AuditEventSerializer(page, many=True).data)
