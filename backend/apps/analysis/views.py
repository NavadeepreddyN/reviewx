import logging
import threading
from django.db import close_old_connections, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit_event
from apps.organizations.models import OrganizationMember
from apps.organizations.permissions import OrgScopedAPIViewMixin
from apps.pull_requests.models import PullRequest
from apps.repositories.models import Repository
from config.pagination import StandardResultsSetPagination
from .models import AnalysisJob, AnalysisRun
from .serializers import AnalysisRunSerializer

logger = logging.getLogger(__name__)


def dispatch_analysis_in_background(run_id: str) -> None:
    """
    Execute a queued AnalysisJob immediately in a daemon thread (non-blocking HTTP),
    claiming the job row atomically via `FOR UPDATE SKIP LOCKED` so it safely cooperates
    with `python manage.py run_analysis_worker` without double-execution.
    """
    def _runner():
        close_old_connections()
        try:
            with transaction.atomic():
                job = (
                    AnalysisJob.objects.select_for_update(skip_locked=True)
                    .filter(analysis_run_id=run_id, status=AnalysisJob.STATUS_PENDING)
                    .first()
                )
                if not job:
                    return
                job.status = AnalysisJob.STATUS_RUNNING
                job.locked_by = f"django-thread:{threading.get_ident()}"
                job.heartbeat_at = timezone.now()
                job.attempts += 1
                job.save(update_fields=["status", "locked_by", "heartbeat_at", "attempts", "updated_at"])

            from .orchestrator import execute_analysis_run

            run = execute_analysis_run(str(run_id))
            AnalysisJob.objects.filter(analysis_run_id=run_id).update(
                status=AnalysisJob.STATUS_FAILED if run.status == AnalysisRun.STATUS_FAILED else AnalysisJob.STATUS_COMPLETED,
                heartbeat_at=timezone.now(),
            )
        except Exception as exc:
            logger.exception("Background analysis thread failed for run %s: %s", run_id, exc)
            AnalysisJob.objects.filter(analysis_run_id=run_id).update(
                status=AnalysisJob.STATUS_FAILED,
                last_error=str(exc)[:1000],
            )
            AnalysisRun.objects.filter(id=run_id).update(
                status=AnalysisRun.STATUS_FAILED,
                error_message=str(exc)[:1000],
                completed_at=timezone.now(),
            )
        finally:
            close_old_connections()

    threading.Thread(target=_runner, name=f"rx-analysis-{str(run_id)[:8]}", daemon=True).start()


@transaction.atomic
def enqueue_analysis_run(repo, pull_request=None, user=None, trigger_type="manual") -> AnalysisRun:
    """Create a Pending AnalysisRun and AnalysisJob immediately without blocking HTTP."""
    commit_sha = (pull_request.head_sha if pull_request else repo.default_branch) or ""
    if pull_request:
        # Cancel superseded pending jobs for older commits on the same PR
        stale_jobs = AnalysisJob.objects.filter(
            analysis_run__pull_request=pull_request,
            status=AnalysisJob.STATUS_PENDING,
        ).exclude(analysis_run__commit_sha=commit_sha)
        stale_run_ids = list(stale_jobs.values_list("analysis_run_id", flat=True))
        if stale_run_ids:
            stale_jobs.update(status=AnalysisJob.STATUS_CANCELLED)
            AnalysisRun.objects.filter(id__in=stale_run_ids).update(
                status=AnalysisRun.STATUS_CANCELLED,
                error_message="Superseded by a newer commit analysis request.",
            )

    run = AnalysisRun.objects.create(
        organization=repo.organization,
        repository=repo,
        pull_request=pull_request,
        triggered_by=user,
        commit_sha=commit_sha,
        trigger_type=trigger_type,
        status=AnalysisRun.STATUS_PENDING,
    )
    AnalysisJob.objects.create(analysis_run=run, status=AnalysisJob.STATUS_PENDING)
    return run


class TriggerRepositoryAnalysisView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "manual_analysis"

    def post(self, request, org_slug, repo_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_DEVELOPER)
        repo = get_object_or_404(Repository, id=repo_id, organization=org)
        run = enqueue_analysis_run(repo=repo, pull_request=None, user=request.user, trigger_type=AnalysisRun.TRIGGER_MANUAL)
        log_audit_event(
            action="analysis.triggered",
            organization=org,
            actor=request.user,
            target_type="analysis_run",
            target_id=str(run.id),
            metadata={"repository": repo.full_name, "branch": repo.default_branch},
            request=request,
        )
        dispatch_analysis_in_background(str(run.id))
        return Response(AnalysisRunSerializer(run).data, status=status.HTTP_202_ACCEPTED)


class TriggerPullRequestAnalysisView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "manual_analysis"

    def post(self, request, org_slug, repo_id, pr_number):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_DEVELOPER)
        repo = get_object_or_404(Repository, id=repo_id, organization=org)
        pr = get_object_or_404(PullRequest, repository=repo, number=pr_number)
        run = enqueue_analysis_run(repo=repo, pull_request=pr, user=request.user, trigger_type=AnalysisRun.TRIGGER_MANUAL)
        log_audit_event(
            action="analysis.triggered",
            organization=org,
            actor=request.user,
            target_type="analysis_run",
            target_id=str(run.id),
            metadata={"repository": repo.full_name, "pr_number": pr.number, "commit_sha": run.commit_sha},
            request=request,
        )
        dispatch_analysis_in_background(str(run.id))
        return Response(AnalysisRunSerializer(run).data, status=status.HTTP_202_ACCEPTED)


class AnalysisRunListView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        qs = (
            AnalysisRun.objects.select_related("repository", "pull_request")
            .prefetch_related("tool_executions", "ai_reviews")
            .filter(organization=org)
        )
        repo_id = (request.query_params.get("repo_id") or "").strip()
        if repo_id:
            qs = qs.filter(repository_id=repo_id)
        pr_id = (request.query_params.get("pull_request_id") or "").strip()
        if pr_id:
            qs = qs.filter(pull_request_id=pr_id)
        pr_num = (request.query_params.get("pr_number") or "").strip()
        if pr_num.isdigit():
            qs = qs.filter(pull_request__number=int(pr_num))
        st = (request.query_params.get("status") or "").strip().lower()
        if st:
            qs = qs.filter(status=st)

        paginator = StandardResultsSetPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(AnalysisRunSerializer(page, many=True).data)


class AnalysisRunDetailView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, org_slug, run_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_READONLY)
        run = get_object_or_404(
            AnalysisRun.objects.select_related("repository", "pull_request").prefetch_related("tool_executions", "ai_reviews"),
            id=run_id,
            organization=org,
        )
        return Response(AnalysisRunSerializer(run).data)


class AnalysisRunCancelView(OrgScopedAPIViewMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, org_slug, run_id):
        org, _ = self.get_org_context(request, org_slug, OrganizationMember.ROLE_DEVELOPER)
        run = get_object_or_404(AnalysisRun, id=run_id, organization=org)
        if run.status != AnalysisRun.STATUS_PENDING:
            return Response(
                {"error": {"code": "conflict", "message": "Only pending analysis runs can be cancelled.", "details": None}},
                status=status.HTTP_409_CONFLICT,
            )
        run.status = AnalysisRun.STATUS_CANCELLED
        run.completed_at = timezone.now()
        run.save(update_fields=["status", "completed_at"])
        AnalysisJob.objects.filter(analysis_run=run, status=AnalysisJob.STATUS_PENDING).update(status=AnalysisJob.STATUS_CANCELLED)
        return Response(AnalysisRunSerializer(run).data)
