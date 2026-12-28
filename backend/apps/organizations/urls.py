from django.urls import path
from .views import (
    OrganizationDetailView,
    OrganizationInvitationRevokeView,
    OrganizationInvitationsView,
    OrganizationListCreateView,
    OrganizationMemberDetailView,
    OrganizationMembersView,
)

urlpatterns = [
    path("", OrganizationListCreateView.as_view(), name="org-list-create"),
    path("<slug:org_slug>/", OrganizationDetailView.as_view(), name="org-detail"),
    path("<slug:org_slug>/members/", OrganizationMembersView.as_view(), name="org-members"),
    path("<slug:org_slug>/members/<uuid:member_id>/", OrganizationMemberDetailView.as_view(), name="org-member-detail"),
    path("<slug:org_slug>/invitations/", OrganizationInvitationsView.as_view(), name="org-invitations"),
    path("<slug:org_slug>/invitations/<uuid:invite_id>/", OrganizationInvitationRevokeView.as_view(), name="org-invite-revoke"),
]
