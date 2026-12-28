from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from config.pagination import StandardResultsSetPagination
from apps.organizations.models import OrganizationMember
from apps.organizations.permissions import OrgScopedAPIViewMixin
from .models import Notification
from .serializers import NotificationSerializer


class NotificationListView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        qs = Notification.objects.filter(organization=org, recipient=request.user)
        if request.query_params.get("unread_only") == "true":
            qs = qs.filter(is_read=False)
        paginator = StandardResultsSetPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(NotificationSerializer(page, many=True).data)


class NotificationUnreadCountView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        count = Notification.objects.filter(organization=org, recipient=request.user, is_read=False).count()
        return Response({"unread_count": count})


class NotificationMarkReadView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, org_slug, notif_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        notif = get_object_or_404(Notification, id=notif_id, organization=org, recipient=request.user)
        if not notif.is_read:
            notif.is_read = True
            notif.read_at = timezone.now()
            notif.save(update_fields=["is_read", "read_at"])
        return Response(NotificationSerializer(notif).data)


class NotificationMarkAllReadView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        updated = Notification.objects.filter(
            organization=org, recipient=request.user, is_read=False
        ).update(is_read=True, read_at=timezone.now())
        return Response({"marked_read": updated})
