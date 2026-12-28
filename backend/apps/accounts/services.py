import hashlib
import secrets
from datetime import timedelta
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken
from .models import PasswordResetToken, User


def set_auth_cookies(response, access_token: str, refresh_token: str | None = None):
    """Attach HttpOnly auth cookies (tokens never exposed to JavaScript)."""
    response.set_cookie(
        settings.AUTH_ACCESS_COOKIE_NAME,
        access_token,
        max_age=int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        path="/",
    )
    if refresh_token:
        response.set_cookie(
            settings.AUTH_REFRESH_COOKIE_NAME,
            refresh_token,
            max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
            httponly=True,
            secure=settings.COOKIE_SECURE,
            samesite=settings.AUTH_COOKIE_SAMESITE,
            path="/api/v1/auth/",
        )
    return response


def clear_auth_cookies(response):
    response.delete_cookie(settings.AUTH_ACCESS_COOKIE_NAME, path="/", samesite=settings.AUTH_COOKIE_SAMESITE)
    response.delete_cookie(settings.AUTH_REFRESH_COOKIE_NAME, path="/api/v1/auth/", samesite=settings.AUTH_COOKIE_SAMESITE)
    return response


def issue_token_pair(user: User) -> tuple[str, str]:
    refresh = RefreshToken.for_user(user)
    return str(refresh.access_token), str(refresh)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


@transaction.atomic
def create_password_reset_request(email: str) -> None:
    """Create a single-use reset token and email it (non-enumerating caller behavior)."""
    normalized = email.strip().lower()
    user = User.objects.filter(email=normalized, is_active=True).first()
    if not user:
        return

    raw_token = secrets.token_urlsafe(32)
    PasswordResetToken.objects.create(
        user=user,
        token_hash=hash_token(raw_token),
        expires_at=timezone.now() + timedelta(hours=1),
    )

    reset_url = f"{settings.FRONTEND_URL}/reset-password?token={raw_token}"
    send_mail(
        subject="Reset your ReviewX password",
        message=(
            f"Hi {user.full_name},\n\n"
            f"Use the link below to reset your ReviewX password (valid for 1 hour):\n{reset_url}\n\n"
            "If you did not request this, you can safely ignore this email."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


@transaction.atomic
def consume_password_reset_token(raw_token: str, new_password: str) -> User:
    token_hash = hash_token(raw_token)
    reset_obj = (
        PasswordResetToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=token_hash, used_at__isnull=True, expires_at__gt=timezone.now())
        .first()
    )
    if not reset_obj:
        raise ValueError("Invalid or expired password reset token.")

    user = reset_obj.user
    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])

    reset_obj.used_at = timezone.now()
    reset_obj.save(update_fields=["used_at"])

    PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(used_at=timezone.now())
    return user
