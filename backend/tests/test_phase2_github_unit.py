"""Phase 2 pure unit tests (no live database or network required)."""
import hashlib
import hmac
from unittest.mock import MagicMock, patch
import pytest
import requests

from apps.integrations.crypto import decrypt_secret, encrypt_secret, mask_secret
from apps.integrations.github_client import (
    GitHubAPIError,
    GitHubAuthError,
    GitHubClient,
    GitHubRateLimitError,
    detect_language_from_path,
    verify_webhook_signature,
)
from apps.integrations.serializers import GitHubConnectionSerializer


class TestCryptoAndMasking:
    def test_encrypt_decrypt_round_trip(self):
        raw = "ghp_superSecretExampleToken987654321"
        cipher = encrypt_secret(raw)
        assert cipher != raw
        assert raw not in cipher
        assert decrypt_secret(cipher) == raw

    def test_decrypt_invalid_ciphertext_raises(self):
        with pytest.raises(ValueError, match="Unable to decrypt"):
            decrypt_secret("not-a-valid-fernet-token")

    def test_mask_secret_hides_middle(self):
        masked = mask_secret("ghp_1234567890abcdef")
        assert masked == "ghp_••••cdef"
        assert "1234567890" not in masked
        assert mask_secret("short") == "••••"
        assert mask_secret("") == ""

    def test_connection_serializer_never_exposes_secrets(self):
        fields = set(GitHubConnectionSerializer.Meta.fields)
        assert "encrypted_token" not in fields
        assert "access_token" not in fields
        assert "webhook_secret_encrypted" not in fields
        assert "webhook_secret" not in fields
        assert "token_hint" in fields
        assert "has_webhook_secret" in fields


class TestWebhookSignatureAndLanguageDetection:
    def test_verify_webhook_signature_valid(self):
        body = b'{"action":"opened","number":42}'
        secret = "top-secret-webhook-key"
        sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        assert verify_webhook_signature(body, sig, secret) is True

    def test_verify_webhook_signature_rejects_invalid(self):
        body = b'{"action":"opened","number":42}'
        secret = "top-secret-webhook-key"
        sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        assert verify_webhook_signature(body + b" ", sig, secret) is False
        assert verify_webhook_signature(body, sig, "wrong-secret") is False
        assert verify_webhook_signature(body, "sha1=deadbeef", secret) is False
        assert verify_webhook_signature(body, "", secret) is False
        assert verify_webhook_signature(b"", sig, secret) is False

    @pytest.mark.parametrize(
        "path,expected",
        [
            ("backend/app/main.py", "Python"),
            ("frontend/src/App.jsx", "JSX"),
            ("frontend/src/api.js", "JavaScript"),
            ("config/settings.yaml", "YAML"),
            ("package-lock.json", "JSON"),
            ("README.md", "Markdown"),
            ("schema.sql", "SQL"),
            ("unknown.xyz", "Other"),
        ],
    )
    def test_detect_language_from_path(self, path, expected):
        assert detect_language_from_path(path) == expected


class TestGitHubClientMocked:
    def _mock_response(self, status_code=200, json_data=None, headers=None, text=""):
        resp = MagicMock()
        resp.status_code = status_code
        resp.headers = headers or {}
        resp.text = text
        resp.content = b"{}" if json_data is not None else b""
        resp.json.return_value = json_data if json_data is not None else {}
        return resp

    def test_verify_token_parses_scopes_and_rate_limit(self):
        client = GitHubClient("ghp_test_token")
        mock_resp = self._mock_response(
            200,
            {"login": "octocat", "name": "The Octocat", "avatar_url": "https://example.com/a.png"},
            {"X-OAuth-Scopes": "repo, checks:write", "X-RateLimit-Remaining": "4998", "X-RateLimit-Reset": "1735000000"},
        )
        with patch.object(client.session, "request", return_value=mock_resp):
            info = client.verify_token()
        assert info["login"] == "octocat"
        assert info["scopes"] == ["repo", "checks:write"]
        assert info["rate_limit_remaining"] == 4998

    def test_401_raises_auth_error(self):
        client = GitHubClient("ghp_bad")
        with patch.object(client.session, "request", return_value=self._mock_response(401, {"message": "Bad credentials"})):
            with pytest.raises(GitHubAuthError):
                client.verify_token()

    def test_403_zero_remaining_raises_rate_limit(self):
        client = GitHubClient("ghp_ok")
        mock_resp = self._mock_response(403, {"message": "rate limit"}, {"X-RateLimit-Remaining": "0", "Retry-After": "60"})
        with patch.object(client.session, "request", return_value=mock_resp):
            with pytest.raises(GitHubRateLimitError) as exc_info:
                client.list_repositories()
        assert exc_info.value.retry_after == 60

    def test_429_raises_rate_limit(self):
        client = GitHubClient("ghp_ok")
        with patch.object(client.session, "request", return_value=self._mock_response(429, {"message": "Too many"})):
            with pytest.raises(GitHubRateLimitError):
                client.list_repositories()

    def test_404_raises_not_found(self):
        client = GitHubClient("ghp_ok")
        with patch.object(client.session, "request", return_value=self._mock_response(404, {"message": "Not Found"})):
            with pytest.raises(GitHubAPIError) as exc_info:
                client.get_repository("acme/missing")
        assert exc_info.value.status_code == 404

    def test_timeout_raises_504(self):
        client = GitHubClient("ghp_ok")
        with patch.object(client.session, "request", side_effect=requests.Timeout("slow")):
            with pytest.raises(GitHubAPIError) as exc_info:
                client.list_repositories()
        assert exc_info.value.status_code == 504
