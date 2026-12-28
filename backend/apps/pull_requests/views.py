from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.integrations.github_client import GitHubAPIError, GitHubClient
from apps.organizations.models import OrganizationMember
from apps.organizations.permissions import OrgScopedAPIViewMixin
from apps.repositories.models import Repository
from apps.repositories.services import sync_single_pull_request
from config.pagination import StandardResultsSetPagination
from .models import PullRequest
from .serializers import ChangedFileSerializer, PullRequestCommitSerializer, PullRequestSerializer


class PullRequestListView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        qs = PullRequest.objects.select_related("repository").filter(repository__organization=org)

        repo_id = (request.query_params.get("repo_id") or "").strip()
        if repo_id:
            qs = qs.filter(repository_id=repo_id)

        state = (request.query_params.get("state") or "").strip().lower()
        if state in (PullRequest.STATE_OPEN, PullRequest.STATE_CLOSED, PullRequest.STATE_MERGED):
            qs = qs.filter(state=state)

        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(title__icontains=search)
                | Q(author_login__icontains=search)
                | Q(repository__full_name__icontains=search)
            )

        paginator = StandardResultsSetPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(PullRequestSerializer(page, many=True).data)


class PullRequestDetailView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug, repo_id, pr_number):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        repo = get_object_or_404(Repository, id=repo_id, organization=org)
        pr = get_object_or_404(PullRequest.objects.select_related("repository"), repository=repo, number=pr_number)
        return Response(PullRequestSerializer(pr).data)


class PullRequestCommitsView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug, repo_id, pr_number):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        repo = get_object_or_404(Repository, id=repo_id, organization=org)
        pr = get_object_or_404(PullRequest, repository=repo, number=pr_number)
        commits = pr.commits.all()
        return Response({"results": PullRequestCommitSerializer(commits, many=True).data})


class PullRequestFilesView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug, repo_id, pr_number):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        repo = get_object_or_404(Repository, id=repo_id, organization=org)
        pr = get_object_or_404(PullRequest, repository=repo, number=pr_number)
        files = pr.changed_files.filter(head_sha=pr.head_sha) if pr.head_sha else pr.changed_files.all()
        return Response({"results": ChangedFileSerializer(files, many=True).data, "head_sha": pr.head_sha})


class PullRequestSyncView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, org_slug, repo_id, pr_number):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_DEVELOPER)
        repo = get_object_or_404(Repository.objects.select_related("github_connection"), id=repo_id, organization=org)
        if not repo.github_connection:
            return Response(
                {"error": {"code": "no_connection", "message": "Repository has no linked GitHub connection.", "details": None}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            client = GitHubClient(repo.github_connection.get_token())
            pr = sync_single_pull_request(repo, client, pr_number)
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
        return Response(PullRequestSerializer(pr).data)
