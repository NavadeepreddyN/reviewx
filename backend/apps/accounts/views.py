from django.conf import settings
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.utils.decorators import method_decorator
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.services import log_audit_event
from .models import User
from .serializers import (
    ChangePasswordSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    UserSerializer,
)
from .services import (
    clear_auth_cookies,
    consume_password_reset_token,
    create_password_reset_request,
    issue_token_pair,
    set_auth_cookies,
)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfCookieView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "ok"})


class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        user.last_login_at = timezone.now()
        user.save(update_fields=["last_login_at"])

        access_token, refresh_token = issue_token_pair(user)
        log_audit_event(
            action="auth.registered",
            actor=user,
            actor_type="user",
            target_type="user",
            target_id=str(user.id),
            request=request,
        )
        response = Response({"user": UserSerializer(user).data}, status=status.HTTP_201_CREATED)
        return set_auth_cookies(response, access_token, refresh_token)


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.last_login_at = timezone.now()
        user.save(update_fields=["last_login_at"])

        access_token, refresh_token = issue_token_pair(user)
        log_audit_event(
            action="auth.logged_in",
            actor=user,
            actor_type="user",
            target_type="user",
            target_id=str(user.id),
            request=request,
        )
        response = Response({"user": UserSerializer(user).data}, status=status.HTTP_200_OK)
        return set_auth_cookies(response, access_token, refresh_token)


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        raw_refresh = request.COOKIES.get(settings.AUTH_REFRESH_COOKIE_NAME)
        if raw_refresh:
            try:
                token = RefreshToken(raw_refresh)
                token.blacklist()
            except (InvalidToken, TokenError):
                pass
        response = Response({"status": "logged_out"}, status=status.HTTP_200_OK)
        return clear_auth_cookies(response)


class RefreshTokenView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        raw_refresh = request.COOKIES.get(settings.AUTH_REFRESH_COOKIE_NAME)
        if not raw_refresh:
            return Response(
                {"error": {"code": "authentication_required", "message": "Refresh token missing.", "details": None}},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        try:
            old_refresh = RefreshToken(raw_refresh)
            user_id = old_refresh.get("user_id")
            user = User.objects.filter(id=user_id, is_active=True).first()
            if not user:
                raise InvalidToken("User inactive or missing.")
            old_refresh.blacklist()
            new_access, new_refresh = issue_token_pair(user)
        except (InvalidToken, TokenError):
            resp = Response(
                {"error": {"code": "invalid_token", "message": "Session expired. Please sign in again.", "details": None}},
                status=status.HTTP_401_UNAUTHORIZED,
            )
            return clear_auth_cookies(resp)

        response = Response({"status": "refreshed"}, status=status.HTTP_200_OK)
        return set_auth_cookies(response, new_access, new_refresh)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"user": UserSerializer(request.user).data})

    def patch(self, request):
        serializer = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        log_audit_event(
            action="account.profile_updated",
            actor=request.user,
            actor_type="user",
            target_type="user",
            target_id=str(request.user.id),
            request=request,
        )
        return Response({"user": UserSerializer(request.user).data})


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "auth"

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password", "updated_at"])
        log_audit_event(
            action="account.password_changed",
            actor=request.user,
            actor_type="user",
            target_type="user",
            target_id=str(request.user.id),
            request=request,
        )
        return Response({"status": "password_updated"})


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        create_password_reset_request(serializer.validated_data["email"])
        return Response(
            {"message": "If an account exists for that email, a password reset link has been sent."}
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = consume_password_reset_token(
                serializer.validated_data["token"],
                serializer.validated_data["new_password"],
            )
        except ValueError as exc:
            return Response(
                {"error": {"code": "invalid_token", "message": str(exc), "details": None}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        log_audit_event(
            action="account.password_reset",
            actor=user,
            actor_type="user",
            target_type="user",
            target_id=str(user.id),
            request=request,
        )
        return Response({"status": "password_reset_complete"})
