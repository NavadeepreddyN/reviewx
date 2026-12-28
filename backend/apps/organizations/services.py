import hashlib
import secrets
from datetime import timedelta
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from .models import Organization, OrganizationInvitation, OrganizationMember


def hash_invite_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


@transaction.atomic
def create_organization_with_owner(user, name: str, description: str = "") -> Organization:
    org = Organization.objects.create(
        name=name.strip(),
        description=description.strip(),
        created_by=user,
        settings={"default_ai_enabled": False, "require_suppression_reason": True},
    )
    OrganizationMember.objects.create(
        organization=org,
        user=user,
        role=OrganizationMember.ROLE_OWNER,
    )
    if getattr(user, "github_oauth_token_encrypted", ""):
        from apps.integrations.services import ensure_oauth_github_connection

        ensure_oauth_github_connection(org, user)
    return org


@transaction.atomic
def create_invitation(org: Organization, invited_by, email: str, role: str) -> tuple[OrganizationInvitation, str]:
    normalized_email = email.strip().lower()
    if OrganizationMember.objects.filter(organization=org, user__email=normalized_email).exists():
        raise ValueError("This user is already a member of the organization.")
    if OrganizationInvitation.objects.filter(
        organization=org,
        email__iexact=normalized_email,
        status=OrganizationInvitation.STATUS_PENDING,
        expires_at__gt=timezone.now(),
    ).exists():
        raise ValueError("A pending invitation already exists for this email.")

    # Mark stale pending invites as expired
    OrganizationInvitation.objects.filter(
        organization=org,
        email__iexact=normalized_email,
        status=OrganizationInvitation.STATUS_PENDING,
        expires_at__lte=timezone.now(),
    ).update(status=OrganizationInvitation.STATUS_EXPIRED)

    raw_token = secrets.token_urlsafe(32)
    invite = OrganizationInvitation.objects.create(
        organization=org,
        email=normalized_email,
        role=role,
        token_hash=hash_invite_token(raw_token),
        invited_by=invited_by,
        expires_at=timezone.now() + timedelta(days=7),
    )

    invite_url = f"{settings.FRONTEND_URL}/invitations/accept?token={raw_token}"
    send_mail(
        subject=f"Invitation to join {org.name} on ReviewX",
        message=(
            f"You have been invited to join {org.name} as {role} on ReviewX.\n\n"
            f"Accept your invitation:\n{invite_url}\n\n"
            "This link expires in 7 days."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[normalized_email],
        fail_silently=True,
    )
    return invite, raw_token


@transaction.atomic
def accept_invitation(raw_token: str, user) -> OrganizationMember:
    token_hash = hash_invite_token(raw_token)
    invite = (
        OrganizationInvitation.objects.select_for_update()
        .select_related("organization")
        .filter(
            token_hash=token_hash,
            status=OrganizationInvitation.STATUS_PENDING,
            expires_at__gt=timezone.now(),
        )
        .first()
    )
    if not invite:
        raise ValueError("Invalid or expired invitation token.")
    if invite.email.lower() != user.email.lower():
        raise ValueError("This invitation was issued to a different email address.")

    member, _ = OrganizationMember.objects.get_or_create(
        organization=invite.organization,
        user=user,
        defaults={"role": invite.role},
    )
    invite.status = OrganizationInvitation.STATUS_ACCEPTED
    invite.accepted_at = timezone.now()
    invite.save(update_fields=["status", "accepted_at"])
    return member
