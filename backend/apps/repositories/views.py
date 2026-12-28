import logging
from django.conf import settings
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit_event
from apps.integrations.github_client import GitHubAPIError, GitHubClient
from apps.integrations.models import GitHubConnection
from apps.organizations.models import OrganizationMember
from apps.organizations.permissions import OrgScopedAPIViewMixin
from apps.pull_requests.models import PullRequest
from config.pagination import StandardResultsSetPagination
from .models import Repository, RepositoryPermission
from .serializers import (
    RepositoryBranchSerializer,
    RepositoryImportSerializer,
    RepositoryPermissionSerializer,
    RepositoryPermissionUpsertSerializer,
    RepositorySerializer,
    RepositoryUpdateSerializer,
)
from .services import import_or_update_repository, sync_repository_metadata, sync_repository_pull_requests

logger = logging.getLogger(__name__)


class RepositoryListView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        qs = (
            Repository.objects.select_related("github_connection")
            .filter(organization=org)
            .annotate(
                pull_request_count=Count("pull_requests", distinct=True),
                open_pr_count=Count("pull_requests", filter=Q(pull_requests__state=PullRequest.STATE_OPEN), distinct=True),
                branch_count=Count("branches", distinct=True),
            )
            .order_by("full_name")
        )
        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(Q(full_name__icontains=search) | Q(primary_language__icontains=search))
        paginator = StandardResultsSetPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(RepositorySerializer(page, many=True).data)


class RepositoryImportView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        serializer = RepositoryImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        conn = get_object_or_404(
            GitHubConnection,
            id=serializer.validated_data["connection_id"],
            organization=org,
        )
        full_name = serializer.validated_data["full_name"].strip()
        if "/" not in full_name:
            return Response(
                {"error": {"code": "validation_error", "message": "Repository name must use owner/repo format.", "details": None}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            client = GitHubClient(conn.get_token())
            gh_repo = client.get_repository(full_name)
            languages = client.get_languages(full_name)
            branches = client.list_branches(full_name)
        except GitHubAPIError as exc:
            return Response(
                {"error": {"code": exc.code, "message": exc.message, "details": None}},
                status=exc.status_code,
            )
        except ValueError as exc:
            return Response(
                {"error": {"code": "decryption_error", "message": str(exc), "details": None}},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        repo = import_or_update_repository(org, conn, request.user, gh_repo, languages, branches)

        synced_prs = 0
        sync_warning = ""
        if serializer.validated_data.get("sync_pull_requests"):
            try:
                synced_prs = sync_repository_pull_requests(repo, client, limit=20)
            except GitHubAPIError as exc:
                sync_warning = f"Repository imported, but pull request sync failed: {exc.message}"

        if serializer.validated_data.get("register_webhook"):
            if settings.GITHUB_WEBHOOK_BASE_URL:
                try:
                    webhook_url = f"{settings.GITHUB_WEBHOOK_BASE_URL}/api/v1/integrations/github/webhooks/"
                    hook = client.create_webhook(repo.full_name, webhook_url, conn.get_webhook_secret())
                    repo.webhook_id = hook.get("id")
                    repo.webhook_configured = True
                    repo.save(update_fields=["webhook_id", "webhook_configured"])
                except (GitHubAPIError, ValueError) as exc:
                    logger.warning("Webhook registration failed for %s: %s", repo.full_name, exc)
                    sync_warning = (sync_warning + " " if sync_warning else "") + f"Webhook registration skipped: {exc}"
            else:
                sync_warning = (
                    (sync_warning + " " if sync_warning else "")
                    + "Set GITHUB_WEBHOOK_BASE_URL in backend .env to enable automatic webhook registration."
                )

        # Automatically enqueue and kick off baseline repository analysis on import
        from apps.analysis.views import dispatch_analysis_in_background, enqueue_analysis_run

        baseline_run = enqueue_analysis_run(repo=repo, pull_request=None, user=request.user, trigger_type="sync")
        dispatch_analysis_in_background(str(baseline_run.id))

        log_audit_event(
            action="repository.imported",
            organization=org,
            actor=request.user,
            target_type="repository",
            target_id=str(repo.id),
            metadata={"full_name": repo.full_name, "synced_prs": synced_prs, "analysis_run_id": str(baseline_run.id)},
            request=request,
        )

        repo.pull_request_count = repo.pull_requests.count()
        repo.open_pr_count = repo.pull_requests.filter(state=PullRequest.STATE_OPEN).count()
        repo.branch_count = repo.branches.count()
        data = RepositorySerializer(repo).data
        data["synced_pull_requests"] = synced_prs
        data["analysis_run_id"] = str(baseline_run.id)
        if sync_warning:
            data["warning"] = sync_warning
        return Response(data, status=status.HTTP_201_CREATED)


class RepositoryDetailView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug, repo_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        repo = get_object_or_404(
            Repository.objects.select_related("github_connection").annotate(
                pull_request_count=Count("pull_requests", distinct=True),
                open_pr_count=Count("pull_requests", filter=Q(pull_requests__state=PullRequest.STATE_OPEN), distinct=True),
                branch_count=Count("branches", distinct=True),
            ),
            id=repo_id,
            organization=org,
        )
        return Response(RepositorySerializer(repo).data)

    def patch(self, request, org_slug, repo_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        repo = get_object_or_404(Repository, id=repo_id, organization=org)
        serializer = RepositoryUpdateSerializer(repo, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        log_audit_event(
            action="repository.updated",
            organization=org,
            actor=request.user,
            target_type="repository",
            target_id=str(repo.id),
            metadata={"fields": list(request.data.keys())},
            request=request,
        )
        repo.pull_request_count = repo.pull_requests.count()
        repo.open_pr_count = repo.pull_requests.filter(state=PullRequest.STATE_OPEN).count()
        repo.branch_count = repo.branches.count()
        return Response(RepositorySerializer(repo).data)

    def delete(self, request, org_slug, repo_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        repo = get_object_or_404(Repository, id=repo_id, organization=org)
        full_name = repo.full_name
        repo_id_str = str(repo.id)
        repo.delete()
        log_audit_event(
            action="repository.deleted",
            organization=org,
            actor=request.user,
            target_type="repository",
            target_id=repo_id_str,
            metadata={"full_name": full_name},
            request=request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class RepositorySyncView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, org_slug, repo_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_DEVELOPER)
        repo = get_object_or_404(Repository.objects.select_related("github_connection"), id=repo_id, organization=org)
        if not repo.github_connection:
            return Response(
                {"error": {"code": "no_connection", "message": "Repository is not linked to an active GitHub connection.", "details": None}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            client = GitHubClient(repo.github_connection.get_token())
            repo = sync_repository_metadata(repo, client)
            synced_prs = sync_repository_pull_requests(repo, client, limit=20)
        except GitHubAPIError as exc:
            return Response(
                {"error": {"code": exc.code, "message": exc.message, "details": None}},
                status=exc.status_code,
            )
        except ValueError as exc:
            return Response(
                {"error": {"code": "decryption_error", "message": str(exc), "details": None}},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        log_audit_event(
            action="repository.synced",
            organization=org,
            actor=request.user,
            target_type="repository",
            target_id=str(repo.id),
            metadata={"full_name": repo.full_name, "synced_prs": synced_prs},
            request=request,
        )
        repo.pull_request_count = repo.pull_requests.count()
        repo.open_pr_count = repo.pull_requests.filter(state=PullRequest.STATE_OPEN).count()
        repo.branch_count = repo.branches.count()
        data = RepositorySerializer(repo).data
        data["synced_pull_requests"] = synced_prs
        return Response(data)


class RepositoryBranchesView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug, repo_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        repo = get_object_or_404(Repository, id=repo_id, organization=org)
        branches = repo.branches.all()
        return Response({"results": RepositoryBranchSerializer(branches, many=True).data})


class RepositoryPermissionsView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug, repo_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        repo = get_object_or_404(Repository, id=repo_id, organization=org)
        perms = repo.permissions.select_related("user").order_by("user__email")
        return Response({"results": RepositoryPermissionSerializer(perms, many=True).data})


class RepositoryPermissionDetailView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request, org_slug, repo_id, user_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        repo = get_object_or_404(Repository, id=repo_id, organization=org)
        member = get_object_or_404(OrganizationMember.objects.select_related("user"), organization=org, user_id=user_id)
        serializer = RepositoryPermissionUpsertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        perm, _ = RepositoryPermission.objects.update_or_create(
            repository=repo,
            user=member.user,
            defaults={"access_level": serializer.validated_data["access_level"]},
        )
        log_audit_event(
            action="repository.permission_updated",
            organization=org,
            actor=request.user,
            target_type="repository_permission",
            target_id=str(perm.id),
            metadata={"repository": repo.full_name, "user": member.user.email, "access_level": perm.access_level},
            request=request,
        )
        return Response(RepositoryPermissionSerializer(perm).data)

    def delete(self, request, org_slug, repo_id, user_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_ADMIN)
        repo = get_object_or_404(Repository, id=repo_id, organization=org)
        perm = get_object_or_404(RepositoryPermission, repository=repo, user_id=user_id)
        perm.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
