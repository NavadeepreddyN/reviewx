import json
import logging
import secrets
import shutil
from django.conf import settings
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit_event
from apps.organizations.models import OrganizationMember
from apps.organizations.permissions import OrgScopedAPIViewMixin
from apps.repositories.models import Repository
from apps.repositories.services import sync_single_pull_request, upsert_pull_request_from_payload
from config.pagination import StandardResultsSetPagination
from .github_client import GitHubAPIError, GitHubAuthError, GitHubClient, GitHubRateLimitError, verify_webhook_signature
from .models import GitHubConnection, WebhookEvent
from .serializers import GitHubConnectionCreateSerializer, GitHubConnectionSerializer, WebhookEventSerializer

logger = logging.getLogger(__name__)

ANALYZER_BINARIES = {
    "semgrep": "semgrep",
    "ruff": "ruff",
    "bandit": "bandit",
    "eslint": "eslint",
    "radon": "radon",
}


class GitHubConnectionListCreateView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        if getattr(request.user, "github_oauth_token_encrypted", ""):
            from .services import ensure_oauth_github_connection

            if not GitHubConnection.objects.filter(
                organization=org,
                auth_type=GitHubConnection.AUTH_OAUTH,
                created_by=request.user,
            ).exists():
                ensure_oauth_github_connection(org, request.user)
        conns = (
            GitHubConnection.objects.filter(organization=org)
            .annotate(repository_count=Count("repositories"))
            .order_by("-created_at")
        )
        return Response({"results": GitHubConnectionSerializer(conns, many=True).data})

    def post(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        serializer = GitHubConnectionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        raw_token = serializer.validated_data["access_token"]
        raw_secret = serializer.validated_data.get("webhook_secret") or secrets.token_hex(24)

        try:
            client = GitHubClient(raw_token)
            info = client.verify_token()
        except GitHubAuthError as exc:
            return Response(
                {"error": {"code": exc.code, "message": exc.message, "details": None}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except GitHubAPIError as exc:
            return Response(
                {"error": {"code": exc.code, "message": exc.message, "details": None}},
                status=exc.status_code,
            )

        conn = GitHubConnection(
            organization=org,
            label=serializer.validated_data["label"].strip(),
            auth_type=serializer.validated_data["auth_type"],
            github_login=info["login"],
            scopes=info["scopes"],
            status=GitHubConnection.STATUS_ACTIVE,
            rate_limit_remaining=info["rate_limit_remaining"],
            last_verified_at=timezone.now(),
            created_by=request.user,
        )
        conn.set_token(raw_token)
        conn.set_webhook_secret(raw_secret)
        conn.save()
        conn.repository_count = 0

        log_audit_event(
            action="integration.github_connected",
            organization=org,
            actor=request.user,
            target_type="github_connection",
            target_id=str(conn.id),
            metadata={"label": conn.label, "github_login": conn.github_login, "token_hint": conn.token_hint},
            request=request,
        )
        return Response(GitHubConnectionSerializer(conn).data, status=status.HTTP_201_CREATED)


class GitHubConnectionVerifyView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, org_slug, conn_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        conn = get_object_or_404(GitHubConnection, id=conn_id, organization=org)
        try:
            client = GitHubClient(conn.get_token())
            info = client.verify_token()
            conn.github_login = info["login"]
            conn.scopes = info["scopes"]
            conn.rate_limit_remaining = info["rate_limit_remaining"]
            conn.status = GitHubConnection.STATUS_ACTIVE
            conn.last_verified_at = timezone.now()
            conn.save(
                update_fields=["github_login", "scopes", "rate_limit_remaining", "status", "last_verified_at", "updated_at"]
            )
        except GitHubAuthError as exc:
            conn.status = GitHubConnection.STATUS_INVALID
            conn.save(update_fields=["status", "updated_at"])
            return Response(
                {"error": {"code": exc.code, "message": exc.message, "details": None}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except GitHubRateLimitError as exc:
            conn.status = GitHubConnection.STATUS_RATE_LIMITED
            conn.save(update_fields=["status", "updated_at"])
            return Response(
                {"error": {"code": exc.code, "message": exc.message, "details": None}},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        except GitHubAPIError as exc:
            return Response(
                {"error": {"code": exc.code, "message": exc.message, "details": None}},
                status=exc.status_code,
            )

        conn.repository_count = conn.repositories.count()
        return Response(GitHubConnectionSerializer(conn).data)


class GitHubConnectionDeleteView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, org_slug, conn_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        conn = get_object_or_404(GitHubConnection, id=conn_id, organization=org)
        label = conn.label
        conn_id_str = str(conn.id)
        conn.delete()
        log_audit_event(
            action="integration.github_deleted",
            organization=org,
            actor=request.user,
            target_type="github_connection",
            target_id=conn_id_str,
            metadata={"label": label},
            request=request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class GitHubAvailableReposView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug, conn_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        conn = get_object_or_404(GitHubConnection, id=conn_id, organization=org)
        page = max(int(request.query_params.get("page", 1) or 1), 1)
        try:
            client = GitHubClient(conn.get_token())
            gh_repos = client.list_repositories(per_page=50, page=page)
        except GitHubAPIError as exc:
            return Response(
                {"error": {"code": exc.code, "message": exc.message, "details": None}},
                status=exc.status_code,
            )

        imported_names = set(
            Repository.objects.filter(organization=org).values_list("full_name", flat=True)
        )
        results = [
            {
                "github_repo_id": r["id"],
                "name": r.get("name", ""),
                "full_name": r.get("full_name", ""),
                "description": r.get("description") or "",
                "private": bool(r.get("private", False)),
                "default_branch": r.get("default_branch") or "main",
                "language": r.get("language") or "",
                "html_url": r.get("html_url") or "",
                "already_imported": r.get("full_name", "") in imported_names,
            }
            for r in gh_repos
        ]
        return Response({"results": results, "page": page})


class WebhookEventListView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        qs = WebhookEvent.objects.select_related("repository").filter(organization=org)
        event_type = request.query_params.get("event_type")
        if event_type:
            qs = qs.filter(event_type=event_type.strip())
        proc_status = request.query_params.get("status")
        if proc_status:
            qs = qs.filter(processing_status=proc_status.strip())
        paginator = StandardResultsSetPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(WebhookEventSerializer(page, many=True).data)


class IntegrationsStatusView(OrgScopedAPIViewMixin, APIView):
    """Report real integration configuration & local analyzer availability (never secrets)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        active_gh = GitHubConnection.objects.filter(organization=org, status=GitHubConnection.STATUS_ACTIVE).count()
        total_gh = GitHubConnection.objects.filter(organization=org).count()

        from analyzers.base import detect_binary

        analyzers = {
            name: {"available": bool(detect_binary(binary)), "binary": binary}
            for name, binary in ANALYZER_BINARIES.items()
        }

        return Response(
            {
                "github": {
                    "configured": active_gh > 0,
                    "active_connections": active_gh,
                    "total_connections": total_gh,
                    "webhook_base_url_configured": bool(settings.GITHUB_WEBHOOK_BASE_URL),
                },
                "sonarqube": {
                    "configured": bool(settings.SONARQUBE_URL and settings.SONARQUBE_TOKEN),
                    "url_set": bool(settings.SONARQUBE_URL),
                },
                "osv": {
                    "configured": True,
                    "endpoint": "https://api.osv.dev/v1/querybatch",
                },
                "ai_provider": {
                    "enabled": bool(settings.AI_ENABLED),
                    "provider": settings.AI_PROVIDER,
                    "model": settings.AI_MODEL or "",
                    "api_key_configured": bool(settings.AI_API_KEY),
                },
                "analyzers": analyzers,
            }
        )


class GitHubWebhookReceiverView(APIView):
    """Public GitHub webhook receiver with strict HMAC-SHA256 verification and delivery idempotency."""

    permission_classes = [AllowAny]
    throttle_scope = "webhook"

    def post(self, request):
        raw_body = request.body or b""
        event_type = (request.headers.get("X-GitHub-Event") or "").strip().lower()
        delivery_id = (request.headers.get("X-GitHub-Delivery") or "").strip()
        signature = (request.headers.get("X-Hub-Signature-256") or "").strip()

        if not delivery_id or not event_type:
            return Response(
                {"error": {"code": "invalid_webhook", "message": "Missing X-GitHub-Event or X-GitHub-Delivery header.", "details": None}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Strict idempotency by X-GitHub-Delivery UUID
        if WebhookEvent.objects.filter(delivery_id=delivery_id).exists():
            return Response({"status": "duplicate", "delivery_id": delivery_id}, status=status.HTTP_200_OK)

        try:
            payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except (ValueError, UnicodeDecodeError):
            return Response(
                {"error": {"code": "invalid_json", "message": "Webhook body must be valid JSON.", "details": None}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        repo_full_name = ((payload.get("repository") or {}).get("full_name") or "").strip()
        action = (payload.get("action") or "").strip().lower()
        summary = {
            "repository": repo_full_name,
            "action": action,
            "pr_number": (payload.get("pull_request") or {}).get("number"),
        }

        repo = (
            Repository.objects.select_related("organization", "github_connection")
            .filter(full_name=repo_full_name)
            .first()
            if repo_full_name
            else None
        )

        secret = ""
        if repo and repo.github_connection:
            try:
                secret = repo.github_connection.get_webhook_secret()
            except ValueError:
                secret = ""

        sig_valid = verify_webhook_signature(raw_body, signature, secret) if secret else False
        if not sig_valid:
            WebhookEvent.objects.create(
                delivery_id=delivery_id,
                organization=repo.organization if repo else None,
                repository=repo,
                event_type=event_type,
                action=action,
                signature_valid=False,
                processing_status=WebhookEvent.STATUS_REJECTED,
                error_message="Invalid or missing HMAC-SHA256 webhook signature.",
                payload_summary=summary,
                processed_at=timezone.now(),
            )
            log_audit_event(
                action="webhook.signature_invalid",
                organization=repo.organization if repo else None,
                actor_type="webhook",
                target_type="repository",
                target_id=str(repo.id) if repo else repo_full_name,
                metadata={"delivery_id": delivery_id, "event_type": event_type},
                request=request,
            )
            return Response(
                {"error": {"code": "invalid_signature", "message": "Webhook signature verification failed.", "details": None}},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        event = WebhookEvent.objects.create(
            delivery_id=delivery_id,
            organization=repo.organization,
            repository=repo,
            event_type=event_type,
            action=action,
            signature_valid=True,
            processing_status=WebhookEvent.STATUS_RECEIVED,
            payload_summary=summary,
        )

        if event_type == "ping":
            event.processing_status = WebhookEvent.STATUS_PROCESSED
            event.processed_at = timezone.now()
            event.save(update_fields=["processing_status", "processed_at"])
            return Response({"status": "processed", "event": "ping"}, status=status.HTTP_200_OK)

        if event_type == "pull_request" and action in ("opened", "synchronize", "reopened", "closed", "edited"):
            gh_pr = payload.get("pull_request") or {}
            pr = upsert_pull_request_from_payload(repo, gh_pr)
            if action in ("opened", "synchronize", "reopened") and repo.github_connection:
                try:
                    client = GitHubClient(repo.github_connection.get_token())
                    sync_single_pull_request(repo, client, pr.number)
                except (GitHubAPIError, ValueError) as exc:
                    logger.warning("PR sync after webhook failed for %s#%s: %s", repo.full_name, pr.number, exc)
                    event.error_message = str(exc)

            queued_run_id = None
            if action in ("opened", "synchronize", "reopened") and repo.auto_analyze_prs:
                from apps.analysis.views import enqueue_analysis_run

                queued_run = enqueue_analysis_run(repo=repo, pull_request=pr, user=None, trigger_type="webhook")
                queued_run_id = str(queued_run.id)

            event.processing_status = WebhookEvent.STATUS_PROCESSED
            event.processed_at = timezone.now()
            event.save(update_fields=["processing_status", "error_message", "processed_at"])
            log_audit_event(
                action="webhook.pull_request_ingested",
                organization=repo.organization,
                actor_type="webhook",
                target_type="pull_request",
                target_id=str(pr.id),
                metadata={"delivery_id": delivery_id, "action": action, "pr_number": pr.number, "analysis_run_id": queued_run_id},
                request=request,
            )
            return Response(
                {
                    "status": "processed",
                    "pull_request_number": pr.number,
                    "action": action,
                    "analysis_run_id": queued_run_id,
                },
                status=status.HTTP_202_ACCEPTED,
            )

        event.processing_status = WebhookEvent.STATUS_IGNORED
        event.processed_at = timezone.now()
        event.save(update_fields=["processing_status", "processed_at"])
        return Response({"status": "ignored", "event": event_type, "action": action}, status=status.HTTP_200_OK)
