from django.db.models import Count, OuterRef, Subquery
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit_event
from .models import Organization, OrganizationInvitation, OrganizationMember
from .permissions import OrgScopedAPIViewMixin
from .serializers import (
    InvitationAcceptSerializer,
    InvitationCreateSerializer,
    MemberRoleUpdateSerializer,
    OrganizationCreateSerializer,
    OrganizationInvitationSerializer,
    OrganizationMemberSerializer,
    OrganizationSerializer,
)
from .services import accept_invitation, create_invitation, create_organization_with_owner


class OrganizationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        role_subquery = OrganizationMember.objects.filter(
            organization=OuterRef("pk"), user=request.user
        ).values("role")[:1]
        orgs = (
            Organization.objects.filter(members__user=request.user)
            .annotate(member_count=Count("members", distinct=True), my_role=Subquery(role_subquery))
            .order_by("name")
        )
        return Response({"results": OrganizationSerializer(orgs, many=True).data})

    def post(self, request):
        serializer = OrganizationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = create_organization_with_owner(
            request.user,
            name=serializer.validated_data["name"],
            description=serializer.validated_data.get("description", ""),
        )
        log_audit_event(
            action="organization.created",
            organization=org,
            actor=request.user,
            target_type="organization",
            target_id=str(org.id),
            metadata={"slug": org.slug},
            request=request,
        )
        org.member_count = 1
        org.my_role = OrganizationMember.ROLE_OWNER
        return Response(OrganizationSerializer(org).data, status=status.HTTP_201_CREATED)


class OrganizationDetailView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, membership = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        org.member_count = org.members.count()
        org.my_role = membership.role
        return Response(OrganizationSerializer(org).data)

    def patch(self, request, org_slug):
        org, membership = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        serializer = OrganizationSerializer(org, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        log_audit_event(
            action="organization.updated",
            organization=org,
            actor=request.user,
            target_type="organization",
            target_id=str(org.id),
            metadata={"fields": list(request.data.keys())},
            request=request,
        )
        org.member_count = org.members.count()
        org.my_role = membership.role
        return Response(OrganizationSerializer(org).data)

    def delete(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_OWNER)
        org_name = org.name
        log_audit_event(
            action="organization.deleted",
            organization=None,
            actor=request.user,
            target_type="organization",
            target_id=str(org.id),
            metadata={"name": org_name, "slug": org.slug},
            request=request,
        )
        org.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationMembersView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        members = org.members.select_related("user").order_by("-joined_at")
        return Response({"results": OrganizationMemberSerializer(members, many=True).data})


class OrganizationMemberDetailView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, org_slug, member_id):
        org, actor_membership = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        member = get_object_or_404(OrganizationMember.objects.select_related("user"), id=member_id, organization=org)
        serializer = MemberRoleUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_role = serializer.validated_data["role"]

        if actor_membership.role != OrganizationMember.ROLE_OWNER and (
            member.role == OrganizationMember.ROLE_OWNER or new_role == OrganizationMember.ROLE_OWNER
        ):
            return Response(
                {"error": {"code": "permission_denied", "message": "Only organization owners can manage owner roles.", "details": None}},
                status=status.HTTP_403_FORBIDDEN,
            )

        if member.role == OrganizationMember.ROLE_OWNER and new_role != OrganizationMember.ROLE_OWNER:
            owners_count = org.members.filter(role=OrganizationMember.ROLE_OWNER).count()
            if owners_count <= 1:
                return Response(
                    {"error": {"code": "last_owner", "message": "Cannot demote the last organization owner.", "details": None}},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        old_role = member.role
        member.role = new_role
        member.save(update_fields=["role"])
        log_audit_event(
            action="member.role_changed",
            organization=org,
            actor=request.user,
            target_type="organization_member",
            target_id=str(member.id),
            metadata={"email": member.user.email, "old_role": old_role, "new_role": new_role},
            request=request,
        )
        return Response(OrganizationMemberSerializer(member).data)

    def delete(self, request, org_slug, member_id):
        org, actor_membership = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        member = get_object_or_404(OrganizationMember.objects.select_related("user"), id=member_id, organization=org)

        if actor_membership.role != OrganizationMember.ROLE_OWNER and member.role == OrganizationMember.ROLE_OWNER:
            return Response(
                {"error": {"code": "permission_denied", "message": "Only owners can remove another owner.", "details": None}},
                status=status.HTTP_403_FORBIDDEN,
            )
        if member.role == OrganizationMember.ROLE_OWNER and org.members.filter(role=OrganizationMember.ROLE_OWNER).count() <= 1:
            return Response(
                {"error": {"code": "last_owner", "message": "Cannot remove the last organization owner.", "details": None}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = member.user.email
        member.delete()
        log_audit_event(
            action="member.removed",
            organization=org,
            actor=request.user,
            target_type="organization_member",
            target_id=str(member_id),
            metadata={"email": email},
            request=request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationInvitationsView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        invites = org.invitations.select_related("invited_by").order_by("-created_at")
        return Response({"results": OrganizationInvitationSerializer(invites, many=True).data})

    def post(self, request, org_slug):
        org, actor_membership = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        serializer = InvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = serializer.validated_data["role"]
        if role == OrganizationMember.ROLE_OWNER and actor_membership.role != OrganizationMember.ROLE_OWNER:
            return Response(
                {"error": {"code": "permission_denied", "message": "Only owners can invite another owner.", "details": None}},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            invite, _ = create_invitation(org, request.user, serializer.validated_data["email"], role)
        except ValueError as exc:
            return Response(
                {"error": {"code": "conflict", "message": str(exc), "details": None}},
                status=status.HTTP_409_CONFLICT,
            )

        log_audit_event(
            action="member.invited",
            organization=org,
            actor=request.user,
            target_type="organization_invitation",
            target_id=str(invite.id),
            metadata={"email": invite.email, "role": invite.role},
            request=request,
        )
        return Response(OrganizationInvitationSerializer(invite).data, status=status.HTTP_201_CREATED)


class OrganizationInvitationRevokeView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, org_slug, invite_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        invite = get_object_or_404(OrganizationInvitation, id=invite_id, organization=org)
        if invite.status != OrganizationInvitation.STATUS_PENDING:
            return Response(
                {"error": {"code": "conflict", "message": "Only pending invitations can be revoked.", "details": None}},
                status=status.HTTP_409_CONFLICT,
            )
        invite.status = OrganizationInvitation.STATUS_REVOKED
        invite.save(update_fields=["status"])
        log_audit_event(
            action="member.invite_revoked",
            organization=org,
            actor=request.user,
            target_type="organization_invitation",
            target_id=str(invite.id),
            metadata={"email": invite.email},
            request=request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvitationAcceptView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = InvitationAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            member = accept_invitation(serializer.validated_data["token"], request.user)
        except ValueError as exc:
            return Response(
                {"error": {"code": "invalid_invitation", "message": str(exc), "details": None}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        log_audit_event(
            action="member.invite_accepted",
            organization=member.organization,
            actor=request.user,
            target_type="organization_member",
            target_id=str(member.id),
            metadata={"role": member.role},
            request=request,
        )
        return Response({
            "organization_slug": member.organization.slug,
            "role": member.role,
        })
