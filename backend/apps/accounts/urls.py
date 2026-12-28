from django.urls import path
from .oauth_views import (
    GitHubOAuthCallbackView,
    GitHubOAuthLoginView,
    GoogleOAuthCallbackView,
    GoogleOAuthLoginView,
    OAuthProvidersStatusView,
)
from .views import (
    ChangePasswordView,
    CsrfCookieView,
    LoginView,
    LogoutView,
    MeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RefreshTokenView,
    RegisterView,
)

urlpatterns = [
    path("csrf/", CsrfCookieView.as_view(), name="auth-csrf"),
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("refresh/", RefreshTokenView.as_view(), name="auth-refresh"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("change-password/", ChangePasswordView.as_view(), name="auth-change-password"),
    path("password-reset/request/", PasswordResetRequestView.as_view(), name="auth-password-reset-request"),
    path("password-reset/confirm/", PasswordResetConfirmView.as_view(), name="auth-password-reset-confirm"),
    # OAuth2 Social Login (GitHub & Google)
    path("oauth/providers/", OAuthProvidersStatusView.as_view(), name="oauth-providers"),
    path("oauth/github/login/", GitHubOAuthLoginView.as_view(), name="oauth-github-login"),
    path("oauth/github/callback/", GitHubOAuthCallbackView.as_view(), name="oauth-github-callback"),
    path("oauth/google/login/", GoogleOAuthLoginView.as_view(), name="oauth-google-login"),
    path("oauth/google/callback/", GoogleOAuthCallbackView.as_view(), name="oauth-google-callback"),
]
