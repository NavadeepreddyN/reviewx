from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied
from .models import Organization, OrganizationMember

ROLE_HIERARCHY = {
    OrganizationMember.ROLE_READONLY: 10,
    OrganizationMember.ROLE_REVIEWER: 20,
    OrganizationMember.ROLE_DEVELOPER: 30,
    OrganizationMember.ROLE_ADMIN: 40,
    OrganizationMember.ROLE_OWNER: 50,
}


def get_org_and_membership(user, org_slug: str, min_role: str = OrganizationMember.ROLE_READONLY):
    """Resolve org by slug and enforce membership & minimum role. Raises 404/403 strictly."""
    org = get_object_or_404(Organization, slug=org_slug)
    membership = OrganizationMember.objects.select_related("organization", "user").filter(
        organization=org,
        user=user,
    ).first()
    if not membership:
        raise PermissionDenied("You do not have access to this organization.")
    if ROLE_HIERARCHY[membership.role] < ROLE_HIERARCHY[min_role]:
        raise PermissionDenied("You do not have sufficient role permissions for this action.")
    return org, membership


def has_role(membership: OrganizationMember, allowed_roles: set[str]) -> bool:
    return membership.role in allowed_roles


class OrgScopedAPIViewMixin:
    """Reusable mixin for strict multi-tenant organization isolation."""

    def get_org_context(self, request, org_slug: str, min_role: str = OrganizationMember.ROLE_READONLY):
        return get_org_and_membership(request.user, org_slug, min_role=min_role)
