"""Phase 2 PostgreSQL integration tests (requires running local PostgreSQL database)."""
import hashlib
import hmac
import json
from unittest.mock import patch
import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.integrations.models import GitHubConnection, WebhookEvent
from apps.organizations.services import create_organization_with_owner
from apps.pull_requests.models import PullRequest
from apps.repositories.models import Repository


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


@pytest.mark.django_db
class TestPhase2GitHubIntegrationAPI:
    def _setup_org_and_repo(self, secret="wh-secret-123"):
        owner = User.objects.create_user("owner@acme.dev", "StrongPassword!2026", "Acme Owner")
        outsider = User.objects.create_user("outsider@other.dev", "StrongPassword!2026", "Other User")
        org = create_organization_with_owner(owner, name="Acme Corp")
        conn = GitHubConnection(organization=org, label="Acme PAT", github_login="acme-bot")
        conn.set_token("ghp_exampleTokenValueForTest1234")
        conn.set_webhook_secret(secret)
        conn.save()
        repo = Repository.objects.create(
            organization=org,
            github_connection=conn,
            github_repo_id=101,
            name="web-app",
            full_name="acme/web-app",
            default_branch="main",
        )
        return owner, outsider, org, conn, repo

    def test_cross_org_isolation_and_secret_safety(self, settings):
        settings.AI_API_KEY = "sk-should-never-leak"
        settings.SONARQUBE_TOKEN = "sqp-should-never-leak"
        owner, outsider, org, conn, repo = self._setup_org_and_repo()

        owner_client = APIClient()
        owner_client.force_authenticate(user=owner)
        outsider_client = APIClient()
        outsider_client.force_authenticate(user=outsider)

        # Outsider is blocked from connections, repos, PRs, webhooks, and status
        assert outsider_client.get(reverse("github-connections", kwargs={"org_slug": org.slug})).status_code == 403
        assert outsider_client.get(reverse("repo-list", kwargs={"org_slug": org.slug})).status_code == 403
        assert outsider_client.get(reverse("pr-list", kwargs={"org_slug": org.slug})).status_code == 403
        assert outsider_client.get(reverse("webhook-events", kwargs={"org_slug": org.slug})).status_code == 403
        assert outsider_client.get(reverse("integrations-status", kwargs={"org_slug": org.slug})).status_code == 403

        # Status endpoint never exposes API keys or tokens
        status_resp = owner_client.get(reverse("integrations-status", kwargs={"org_slug": org.slug}))
        assert status_resp.status_code == 200
        raw_status = json.dumps(status_resp.data)
        assert "sk-should-never-leak" not in raw_status
        assert "sqp-should-never-leak" not in raw_status
        assert status_resp.data["ai_provider"]["api_key_configured"] is True

        # Connections response never exposes raw or encrypted tokens
        conn_resp = owner_client.get(reverse("github-connections", kwargs={"org_slug": org.slug}))
        assert conn_resp.status_code == 200
        raw_conn = json.dumps(conn_resp.data)
        assert "ghp_exampleTokenValueForTest1234" not in raw_conn
        assert "encrypted_token" not in raw_conn

    def test_webhook_hmac_verification_and_idempotency(self):
        secret = "wh-secret-123"
        _, _, org, conn, repo = self._setup_org_and_repo(secret=secret)
        client = APIClient()
        url = reverse("github-webhook-receiver")

        payload = {
            "action": "opened",
            "repository": {"full_name": repo.full_name},
            "pull_request": {
                "id": 555,
                "number": 7,
                "title": "Add authentication middleware",
                "state": "open",
                "user": {"login": "alice"},
                "base": {"ref": "main"},
                "head": {"ref": "feat/auth", "sha": "abc1234567890"},
            },
        }
        raw = json.dumps(payload).encode("utf-8")

        # Invalid signature -> 401 + AuditEvent
        bad_resp = client.post(
            url,
            data=raw,
            content_type="application/json",
            HTTP_X_GITHUB_EVENT="pull_request",
            HTTP_X_GITHUB_DELIVERY="deliv-bad-001",
            HTTP_X_HUB_SIGNATURE_256="sha256=invalid",
        )
        assert bad_resp.status_code == 401
        assert AuditEvent.objects.filter(organization=org, action="webhook.signature_invalid").exists()
        assert PullRequest.objects.count() == 0

        # Valid signature -> 202 + PR upserted
        with patch("apps.integrations.views.sync_single_pull_request"):
            ok_resp = client.post(
                url,
                data=raw,
                content_type="application/json",
                HTTP_X_GITHUB_EVENT="pull_request",
                HTTP_X_GITHUB_DELIVERY="deliv-ok-001",
                HTTP_X_HUB_SIGNATURE_256=_sign(raw, secret),
            )
        assert ok_resp.status_code == 202
        assert PullRequest.objects.filter(repository=repo, number=7).exists()
        assert WebhookEvent.objects.filter(delivery_id="deliv-ok-001", signature_valid=True).count() == 1

        # Duplicate delivery ID -> 200 duplicate, no extra rows
        dup_resp = client.post(
            url,
            data=raw,
            content_type="application/json",
            HTTP_X_GITHUB_EVENT="pull_request",
            HTTP_X_GITHUB_DELIVERY="deliv-ok-001",
            HTTP_X_HUB_SIGNATURE_256=_sign(raw, secret),
        )
        assert dup_resp.status_code == 200
        assert dup_resp.data["status"] == "duplicate"
        assert PullRequest.objects.filter(repository=repo, number=7).count() == 1
        assert WebhookEvent.objects.filter(delivery_id="deliv-ok-001").count() == 1
