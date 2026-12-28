import pytest
from django.core import mail
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import PasswordResetToken, User
from apps.audit.models import AuditEvent
from apps.organizations.models import Organization, OrganizationInvitation, OrganizationMember


@pytest.fixture
def api_client():
    return APIClient(enforce_csrf_checks=True)


def _bootstrap_csrf(client):
    resp = client.get(reverse("auth-csrf"))
    assert resp.status_code == 200
    return client.cookies["csrftoken"].value


@pytest.mark.django_db
class TestAuthenticationFlow:
    def test_register_login_me_logout_flow(self, api_client):
        csrf = _bootstrap_csrf(api_client)
        reg = api_client.post(
            reverse("auth-register"),
            {"email": "Alice@Example.com", "full_name": "Alice Mercer", "password": "StrongPassword!2026"},
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert reg.status_code == 201
        assert reg.data["user"]["email"] == "alice@example.com"
        assert "rx_access_token" in api_client.cookies
        assert "rx_refresh_token" in api_client.cookies
        # Tokens must never leak in JSON body
        assert "access" not in reg.data
        assert "refresh" not in reg.data

        me = api_client.get(reverse("auth-me"))
        assert me.status_code == 200
        assert me.data["user"]["full_name"] == "Alice Mercer"

        # Unsafe request without CSRF token must be rejected
        bad_patch = api_client.patch(reverse("auth-me"), {"full_name": "Hacked"})
        assert bad_patch.status_code == 403

        # With CSRF succeeds
        good_patch = api_client.patch(
            reverse("auth-me"),
            {"job_title": "Staff Engineer"},
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert good_patch.status_code == 200
        assert good_patch.data["user"]["job_title"] == "Staff Engineer"

        # Logout clears cookies
        logout = api_client.post(reverse("auth-logout"), HTTP_X_CSRFTOKEN=csrf)
        assert logout.status_code == 200
        assert api_client.cookies["rx_access_token"].value == ""

        # Subsequent /me is 401
        assert api_client.get(reverse("auth-me")).status_code == 401

    def test_password_reset_flow_is_non_enumerating(self, api_client):
        User.objects.create_user("bob@example.com", "OldPassword!2026", "Bob Vance")
        csrf = _bootstrap_csrf(api_client)

        r_unknown = api_client.post(
            reverse("auth-password-reset-request"),
            {"email": "nobody@example.com"},
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert r_unknown.status_code == 200
        assert len(mail.outbox) == 0

        r_known = api_client.post(
            reverse("auth-password-reset-request"),
            {"email": "bob@example.com"},
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert r_known.status_code == 200
        assert len(mail.outbox) == 1
        assert PasswordResetToken.objects.count() == 1

        raw_token = mail.outbox[0].body.split("token=")[1].splitlines()[0].strip()
        confirm = api_client.post(
            reverse("auth-password-reset-confirm"),
            {"token": raw_token, "new_password": "BrandNewPassword!2026"},
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert confirm.status_code == 200

        # Token cannot be reused
        reuse = api_client.post(
            reverse("auth-password-reset-confirm"),
            {"token": raw_token, "new_password": "AnotherPassword!2026"},
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert reuse.status_code == 400


@pytest.mark.django_db
class TestOrganizationsAndIsolation:
    def test_org_isolation_and_rbac(self, api_client):
        owner_client = APIClient()
        outsider_client = APIClient()

        owner = User.objects.create_user("owner@acme.dev", "StrongPassword!2026", "Owner User")
        outsider = User.objects.create_user("outsider@other.dev", "StrongPassword!2026", "Outsider User")
        owner_client.force_authenticate(user=owner)
        outsider_client.force_authenticate(user=outsider)

        org_resp = owner_client.post(reverse("org-list-create"), {"name": "Acme Engineering"})
        assert org_resp.status_code == 201
        slug = org_resp.data["slug"]
        assert org_resp.data["my_role"] == "owner"

        # Outsider cannot read org, members, audit, or notifications
        assert outsider_client.get(reverse("org-detail", kwargs={"org_slug": slug})).status_code == 403
        assert outsider_client.get(reverse("org-members", kwargs={"org_slug": slug})).status_code == 403
        assert outsider_client.get(reverse("org-audit-events", kwargs={"org_slug": slug})).status_code == 403
        assert outsider_client.get(reverse("org-notifications", kwargs={"org_slug": slug})).status_code == 403

        # Cannot demote or remove last owner
        owner_member = OrganizationMember.objects.get(organization__slug=slug, user=owner)
        demote = owner_client.patch(
            reverse("org-member-detail", kwargs={"org_slug": slug, "member_id": owner_member.id}),
            {"role": "admin"},
        )
        assert demote.status_code == 400

        # Invite outsider as readonly and accept
        invite = owner_client.post(
            reverse("org-invitations", kwargs={"org_slug": slug}),
            {"email": "outsider@other.dev", "role": "readonly"},
        )
        assert invite.status_code == 201
        raw_token = mail.outbox[-1].body.split("token=")[1].splitlines()[0].strip()

        accept = outsider_client.post(reverse("invitation-accept"), {"token": raw_token})
        assert accept.status_code == 200
        assert accept.data["role"] == "readonly"

        # Readonly can view org, but cannot view audit events (Admin+) or edit org
        assert outsider_client.get(reverse("org-detail", kwargs={"org_slug": slug})).status_code == 200
        assert outsider_client.get(reverse("org-audit-events", kwargs={"org_slug": slug})).status_code == 403
        assert outsider_client.patch(reverse("org-detail", kwargs={"org_slug": slug}), {"name": "Hijack"}).status_code == 403

        # Audit log recorded org creation & invitation
        assert AuditEvent.objects.filter(organization__slug=slug, action="organization.created").exists()
        assert AuditEvent.objects.filter(organization__slug=slug, action="member.invited").exists()
        accepted_invite = OrganizationInvitation.objects.get(email="outsider@other.dev")
        assert accepted_invite.status == "accepted"

        # Cannot revoke an already-accepted invitation
        revoke_resp = owner_client.delete(
            reverse("org-invite-revoke", kwargs={"org_slug": slug, "invite_id": accepted_invite.id})
        )
        assert revoke_resp.status_code == 409

        # Admin cannot invite or promote to owner
        admin = User.objects.create_user("admin@acme.dev", "StrongPassword!2026", "Admin User")
        OrganizationMember.objects.create(organization=Organization.objects.get(slug=slug), user=admin, role="admin")
        admin_client = APIClient()
        admin_client.force_authenticate(user=admin)
        admin_invite_owner = admin_client.post(
            reverse("org-invitations", kwargs={"org_slug": slug}),
            {"email": "newowner@acme.dev", "role": "owner"},
        )
        assert admin_invite_owner.status_code == 403

    def test_audit_metadata_redacts_secrets(self):
        from apps.audit.services import _scrub_metadata
        cleaned = _scrub_metadata({"github_token": "ghp_secret", "safe_key": "ok", "nested": {"api_key": "sk-123"}})
        assert cleaned["github_token"] == "[REDACTED]"
        assert cleaned["safe_key"] == "ok"
        assert cleaned["nested"]["api_key"] == "[REDACTED]"
