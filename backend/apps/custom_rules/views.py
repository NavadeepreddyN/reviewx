from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit_event
from apps.organizations.models import OrganizationMember
from apps.organizations.permissions import OrgScopedAPIViewMixin
from .models import CustomRule
from .serializers import CustomRuleSerializer


class CustomRuleListCreateView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        rules = CustomRule.objects.filter(organization=org)
        return Response({"results": CustomRuleSerializer(rules, many=True).data})

    def post(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_DEVELOPER)
        serializer = CustomRuleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rule = serializer.save(organization=org, created_by=request.user)
        log_audit_event(
            action="custom_rule.created",
            organization=org,
            actor=request.user,
            target_type="custom_rule",
            target_id=str(rule.id),
            metadata={"name": rule.name, "rule_type": rule.rule_type, "severity": rule.severity},
            request=request,
        )
        return Response(CustomRuleSerializer(rule).data, status=status.HTTP_201_CREATED)


class CustomRuleDetailView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, org_slug, rule_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_DEVELOPER)
        rule = get_object_or_404(CustomRule, id=rule_id, organization=org)
        serializer = CustomRuleSerializer(rule, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        log_audit_event(
            action="custom_rule.updated",
            organization=org,
            actor=request.user,
            target_type="custom_rule",
            target_id=str(rule.id),
            metadata={"name": rule.name, "is_enabled": rule.is_enabled},
            request=request,
        )
        return Response(CustomRuleSerializer(rule).data)

    def delete(self, request, org_slug, rule_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        rule = get_object_or_404(CustomRule, id=rule_id, organization=org)
        name = rule.name
        rule.delete()
        log_audit_event(
            action="custom_rule.deleted",
            organization=org,
            actor=request.user,
            target_type="custom_rule",
            target_id=str(rule_id),
            metadata={"name": name},
            request=request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
