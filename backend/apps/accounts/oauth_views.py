"""Standard OAuth2 login flows for GitHub and Google (CSRF state-verified, HttpOnly JWT cookies)."""
import hmac
import logging
import secrets
from urllib.parse import urlencode
import requests
from django.conf import settings
from django.shortcuts import redirect
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit_event
from .models import User
from .services import issue_token_pair, set_auth_cookies

logger = logging.getLogger(__name__)

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_USER_URL = "https://api.github.com/user"
GITHUB_EMAILS_URL = "https://api.github.com/user/emails"

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


def build_oauth_authorize_url(provider: str, state: str) -> str:
    if provider == "github":
        params = {
            "client_id": settings.GITHUB_OAUTH_CLIENT_ID,
            "redirect_uri": settings.GITHUB_OAUTH_REDIRECT_URI,
            "scope": "read:user user:email repo",
            "state": state,
        }
        return f"{GITHUB_AUTHORIZE_URL}?{urlencode(params)}"
    if provider == "google":
        params = {
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
        }
        return f"{GOOGLE_AUTHORIZE_URL}?{urlencode(params)}"
    raise ValueError(f"Unsupported OAuth provider: {provider}")


def _verify_state(request, provider: str, received_state: str) -> bool:
    cookie_val = request.COOKIES.get(settings.OAUTH_STATE_COOKIE_NAME) or ""
    if not cookie_val or not received_state or ":" not in cookie_val:
        return False
    cookie_provider, cookie_state = cookie_val.split(":", 1)
    return cookie_provider == provider and hmac.compare_digest(cookie_state, received_state)


def _set_state_cookie(response, provider: str, state: str):
    response.set_cookie(
        settings.OAUTH_STATE_COOKIE_NAME,
        f"{provider}:{state}",
        max_age=600,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="Lax",
        path="/api/v1/auth/oauth/",
    )
    return response


def _redirect_login_error(code: str):
    resp = redirect(f"{settings.FRONTEND_URL}/login?error={code}")
    resp.delete_cookie(settings.OAUTH_STATE_COOKIE_NAME, path="/api/v1/auth/oauth/")
    return resp


def _post_oauth_redirect_url(user: User) -> str:
    """Send returning users directly to their existing organization dashboard (no fresh onboarding)."""
    from apps.organizations.models import OrganizationMember

    membership = (
        OrganizationMember.objects.select_related("organization")
        .filter(user=user)
        .order_by("joined_at")
        .first()
    )
    if membership:
        return f"{settings.FRONTEND_URL}/o/{membership.organization.slug}/dashboard"
    return f"{settings.FRONTEND_URL}/onboarding"


def _upsert_oauth_user(
    provider: str,
    subject: str,
    email: str,
    full_name: str,
    avatar_url: str = "",
    github_username: str = "",
) -> User:
    normalized_email = email.strip().lower()
    user = User.objects.filter(auth_provider=provider, oauth_subject=str(subject)).first()
    if not user:
        user = User.objects.filter(email__iexact=normalized_email).first()
    if not user:
        user = User(
            email=normalized_email,
            full_name=(full_name or normalized_email.split("@")[0])[:150],
            avatar_url=avatar_url[:200] if avatar_url else "",
            github_username=github_username[:100] if github_username else "",
            email_verified=True,
            auth_provider=provider,
            oauth_subject=str(subject),
            is_active=True,
        )
        user.set_unusable_password()
    else:
        user.email_verified = True
        if not user.oauth_subject:
            user.auth_provider = provider
            user.oauth_subject = str(subject)
        if avatar_url and not user.avatar_url:
            user.avatar_url = avatar_url[:200]
        if github_username and not user.github_username:
            user.github_username = github_username[:100]
    user.last_login_at = timezone.now()
    user.save()
    return user


class OAuthProvidersStatusView(APIView):
    """Public endpoint reporting which OAuth login providers are configured (booleans only)."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            {
                "github": {
                    "configured": bool(settings.GITHUB_OAUTH_CLIENT_ID and settings.GITHUB_OAUTH_CLIENT_SECRET),
                    "login_url": "/api/v1/auth/oauth/github/login/",
                },
                "google": {
                    "configured": bool(settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET),
                    "login_url": "/api/v1/auth/oauth/google/login/",
                },
            }
        )


class GitHubOAuthLoginView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if not settings.GITHUB_OAUTH_CLIENT_ID or not settings.GITHUB_OAUTH_CLIENT_SECRET:
            return _redirect_login_error("github_not_configured")
        state = secrets.token_urlsafe(32)
        response = redirect(build_oauth_authorize_url("github", state))
        return _set_state_cookie(response, "github", state)


class GitHubOAuthCallbackView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        code = (request.GET.get("code") or "").strip()
        state = (request.GET.get("state") or "").strip()
        if not code or not _verify_state(request, "github", state):
            return _redirect_login_error("oauth_state_mismatch")

        try:
            token_resp = requests.post(
                GITHUB_TOKEN_URL,
                headers={"Accept": "application/json"},
                data={
                    "client_id": settings.GITHUB_OAUTH_CLIENT_ID,
                    "client_secret": settings.GITHUB_OAUTH_CLIENT_SECRET,
                    "code": code,
                    "redirect_uri": settings.GITHUB_OAUTH_REDIRECT_URI,
                },
                timeout=15,
            )
            access_token = token_resp.json().get("access_token")
            if not access_token:
                return _redirect_login_error("oauth_failed")

            gh_headers = {
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
            }
            profile = requests.get(GITHUB_USER_URL, headers=gh_headers, timeout=15).json()
            emails = requests.get(GITHUB_EMAILS_URL, headers=gh_headers, timeout=15).json()
        except (requests.RequestException, ValueError) as exc:
            logger.warning("GitHub OAuth callback failed: %s", exc)
            return _redirect_login_error("oauth_failed")

        verified_email = ""
        if isinstance(emails, list):
            for entry in emails:
                if entry.get("primary") and entry.get("verified") and entry.get("email"):
                    verified_email = entry["email"]
                    break
            if not verified_email:
                for entry in emails:
                    if entry.get("verified") and entry.get("email"):
                        verified_email = entry["email"]
                        break
        if not verified_email:
            return _redirect_login_error("email_unverified")

        user = _upsert_oauth_user(
            provider="github",
            subject=str(profile.get("id") or ""),
            email=verified_email,
            full_name=profile.get("name") or profile.get("login") or "",
            avatar_url=profile.get("avatar_url") or "",
            github_username=profile.get("login") or "",
        )
        # Store encrypted GitHub OAuth token at rest and auto-link owned/admin orgs
        from apps.integrations.crypto import encrypt_secret
        from apps.integrations.services import ensure_oauth_github_connection
        from apps.organizations.models import OrganizationMember

        user.github_oauth_token_encrypted = encrypt_secret(access_token)
        user.save(update_fields=["github_oauth_token_encrypted", "updated_at"])

        admin_memberships = OrganizationMember.objects.select_related("organization").filter(
            user=user,
            role__in=[OrganizationMember.ROLE_OWNER, OrganizationMember.ROLE_ADMIN],
        )
        for membership in admin_memberships:
            ensure_oauth_github_connection(membership.organization, user)

        jwt_access, jwt_refresh = issue_token_pair(user)
        log_audit_event(
            action="auth.oauth_logged_in",
            actor=user,
            actor_type="user",
            target_type="user",
            target_id=str(user.id),
            metadata={"provider": "github"},
            request=request,
        )
        resp = redirect(_post_oauth_redirect_url(user))
        resp.delete_cookie(settings.OAUTH_STATE_COOKIE_NAME, path="/api/v1/auth/oauth/")
        return set_auth_cookies(resp, jwt_access, jwt_refresh)


class GoogleOAuthLoginView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if not settings.GOOGLE_OAUTH_CLIENT_ID or not settings.GOOGLE_OAUTH_CLIENT_SECRET:
            return _redirect_login_error("google_not_configured")
        state = secrets.token_urlsafe(32)
        response = redirect(build_oauth_authorize_url("google", state))
        return _set_state_cookie(response, "google", state)


class GoogleOAuthCallbackView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        code = (request.GET.get("code") or "").strip()
        state = (request.GET.get("state") or "").strip()
        if not code or not _verify_state(request, "google", state):
            return _redirect_login_error("oauth_state_mismatch")

        try:
            token_resp = requests.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
                    "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
                },
                timeout=15,
            )
            access_token = token_resp.json().get("access_token")
            if not access_token:
                return _redirect_login_error("oauth_failed")

            userinfo = requests.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=15,
            ).json()
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Google OAuth callback failed: %s", exc)
            return _redirect_login_error("oauth_failed")

        if not userinfo.get("email") or not userinfo.get("email_verified"):
            return _redirect_login_error("email_unverified")

        user = _upsert_oauth_user(
            provider="google",
            subject=str(userinfo.get("sub") or ""),
            email=userinfo["email"],
            full_name=userinfo.get("name") or userinfo["email"].split("@")[0],
            avatar_url=userinfo.get("picture") or "",
        )
        jwt_access, jwt_refresh = issue_token_pair(user)
        log_audit_event(
            action="auth.oauth_logged_in",
            actor=user,
            actor_type="user",
            target_type="user",
            target_id=str(user.id),
            metadata={"provider": "google"},
            request=request,
        )
        resp = redirect(_post_oauth_redirect_url(user))
        resp.delete_cookie(settings.OAUTH_STATE_COOKIE_NAME, path="/api/v1/auth/oauth/")
        return set_auth_cookies(resp, jwt_access, jwt_refresh)
