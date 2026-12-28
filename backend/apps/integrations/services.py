"""Helper services for auto-linking GitHub OAuth tokens as encrypted org connections."""
import secrets
from django.utils import timezone
from apps.integrations.crypto import decrypt_secret, mask_secret
from .models import GitHubConnection


def ensure_oauth_github_connection(org, user, raw_scopes: list[str] | None = None) -> GitHubConnection | None:
    """
    If `user` signed in via GitHub OAuth with a stored encrypted token, create or refresh
    an org-scoped GitHubConnection automatically so repositories appear without manual PAT entry.
    """
    if not org or not user or not getattr(user, "github_oauth_token_encrypted", ""):
        return None

    try:
        raw_token = decrypt_secret(user.github_oauth_token_encrypted)
    except ValueError:
        return None

    if not raw_token:
        return None

    login = user.github_username or user.email.split("@")[0]
    conn = GitHubConnection.objects.filter(
        organization=org,
        auth_type=GitHubConnection.AUTH_OAUTH,
        created_by=user,
    ).first()

    if not conn:
        conn = GitHubConnection(
            organization=org,
            label=f"GitHub OAuth (@{login})"[:120],
            auth_type=GitHubConnection.AUTH_OAUTH,
            github_login=login,
            encrypted_token=user.github_oauth_token_encrypted,
            token_hint=mask_secret(raw_token),
            scopes=raw_scopes or ["read:user", "user:email", "repo"],
            status=GitHubConnection.STATUS_ACTIVE,
            last_verified_at=timezone.now(),
            created_by=user,
        )
        conn.set_webhook_secret(secrets.token_hex(24))
        conn.save()
    else:
        conn.encrypted_token = user.github_oauth_token_encrypted
        conn.token_hint = mask_secret(raw_token)
        conn.github_login = login
        if raw_scopes:
            conn.scopes = raw_scopes
        conn.status = GitHubConnection.STATUS_ACTIVE
        conn.last_verified_at = timezone.now()
        conn.save(
            update_fields=[
                "encrypted_token",
                "token_hint",
                "github_login",
                "scopes",
                "status",
                "last_verified_at",
                "updated_at",
            ]
        )
    return conn
