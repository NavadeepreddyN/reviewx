"""Pure unit tests for GitHub and Google OAuth2 login helpers and error guards."""
from urllib.parse import parse_qs, urlparse
from django.test import RequestFactory
from rest_framework.test import APIClient

from apps.accounts.oauth_views import _verify_state, build_oauth_authorize_url


class TestOAuthUnit:
    def test_build_github_authorize_url(self, settings):
        settings.GITHUB_OAUTH_CLIENT_ID = "gh-client-123"
        settings.GITHUB_OAUTH_REDIRECT_URI = "http://localhost:5173/api/v1/auth/oauth/github/callback/"
        url = build_oauth_authorize_url("github", "state-abc")
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        assert parsed.netloc == "github.com"
        assert qs["client_id"] == ["gh-client-123"]
        assert qs["state"] == ["state-abc"]
        assert "user:email" in qs["scope"][0]
        assert "repo" in qs["scope"][0]

    def test_build_google_authorize_url(self, settings):
        settings.GOOGLE_OAUTH_CLIENT_ID = "goog-client-456"
        settings.GOOGLE_OAUTH_REDIRECT_URI = "http://localhost:5173/api/v1/auth/oauth/google/callback/"
        url = build_oauth_authorize_url("google", "state-xyz")
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        assert parsed.netloc == "accounts.google.com"
        assert qs["client_id"] == ["goog-client-456"]
        assert qs["state"] == ["state-xyz"]
        assert qs["response_type"] == ["code"]
        assert "email" in qs["scope"][0]

    def test_verify_state_constant_time(self, settings):
        rf = RequestFactory()
        req = rf.get("/api/v1/auth/oauth/github/callback/")
        req.COOKIES[settings.OAUTH_STATE_COOKIE_NAME] = "github:good-state"
        assert _verify_state(req, "github", "good-state") is True
        assert _verify_state(req, "github", "wrong-state") is False
        assert _verify_state(req, "google", "good-state") is False

    def test_providers_endpoint_never_leaks_secrets(self, settings):
        settings.GITHUB_OAUTH_CLIENT_ID = "id-gh"
        settings.GITHUB_OAUTH_CLIENT_SECRET = "super-secret-gh"
        settings.GOOGLE_OAUTH_CLIENT_ID = ""
        settings.GOOGLE_OAUTH_CLIENT_SECRET = ""
        resp = APIClient().get("/api/v1/auth/oauth/providers/")
        assert resp.status_code == 200
        assert resp.data["github"]["configured"] is True
        assert resp.data["google"]["configured"] is False
        assert "super-secret-gh" not in str(resp.data)

    def test_missing_oauth_credentials_redirect_safely(self, settings):
        settings.GITHUB_OAUTH_CLIENT_ID = ""
        settings.GITHUB_OAUTH_CLIENT_SECRET = ""
        settings.GOOGLE_OAUTH_CLIENT_ID = ""
        settings.GOOGLE_OAUTH_CLIENT_SECRET = ""
        client = APIClient()
        r_gh = client.get("/api/v1/auth/oauth/github/login/")
        assert r_gh.status_code == 302
        assert "github_not_configured" in r_gh["Location"]
        r_goog = client.get("/api/v1/auth/oauth/google/login/")
        assert r_goog.status_code == 302
        assert "google_not_configured" in r_goog["Location"]
