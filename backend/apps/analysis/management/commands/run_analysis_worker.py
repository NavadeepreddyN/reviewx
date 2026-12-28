"""
Django management command worker for non-blocking ReviewX analysis jobs.
Uses PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` — zero Redis or Celery required.
"""
from datetime import timedelta
import os
import socket
import time
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import OperationalError, close_old_connections, transaction
from django.utils import timezone

from apps.analysis.models import AnalysisJob, AnalysisRun
from apps.analysis.orchestrator import execute_analysis_run


class Command(BaseCommand):
    help = "Run the PostgreSQL-backed ReviewX code analysis worker loop."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Claim and process at most one pending job then exit.")
        parser.add_argument("--poll-interval", type=float, default=2.0, help="Idle poll interval in seconds.")

    def _recover_stale_jobs(self):
        cutoff = timezone.now() - timedelta(seconds=settings.ANALYSIS_STALE_TIMEOUT_SECONDS)
        stale_jobs = AnalysisJob.objects.filter(status=AnalysisJob.STATUS_RUNNING, heartbeat_at__lt=cutoff)
        for job in stale_jobs:
            if job.attempts < job.max_attempts:
                job.status = AnalysisJob.STATUS_PENDING
                job.locked_by = ""
                job.next_attempt_at = timezone.now() + timedelta(seconds=10 * job.attempts)
                job.last_error = "Recovered after stale worker heartbeat."
                job.save(update_fields=["status", "locked_by", "next_attempt_at", "last_error", "updated_at"])
            else:
                job.status = AnalysisJob.STATUS_FAILED
                job.last_error = "Exceeded max attempts after stale heartbeat."
                job.save(update_fields=["status", "last_error", "updated_at"])
                job.analysis_run.status = AnalysisRun.STATUS_FAILED
                job.analysis_run.error_message = job.last_error
                job.analysis_run.completed_at = timezone.now()
                job.analysis_run.save(update_fields=["status", "error_message", "completed_at"])

    def _claim_next_job(self, worker_id: str) -> AnalysisJob | None:
        with transaction.atomic():
            job = (
                AnalysisJob.objects.select_for_update(skip_locked=True)
                .select_related("analysis_run")
                .filter(status=AnalysisJob.STATUS_PENDING, next_attempt_at__lte=timezone.now())
                .order_by("-priority", "created_at")
                .first()
            )
            if not job:
                return None
            job.status = AnalysisJob.STATUS_RUNNING
            job.locked_by = worker_id
            job.heartbeat_at = timezone.now()
            job.attempts += 1
            job.save(update_fields=["status", "locked_by", "heartbeat_at", "attempts", "updated_at"])
            return job

    def handle(self, *args, **options):
        once = options["once"]
        interval = max(float(options["poll_interval"]), 0.5)
        worker_id = f"{socket.gethostname()}:{os.getpid()}"
        self.stdout.write(self.style.SUCCESS(f"ReviewX analysis worker started ({worker_id})."))

        while True:
            try:
                close_old_connections()
                self._recover_stale_jobs()
                job = self._claim_next_job(worker_id)
            except OperationalError as db_exc:
                self.stderr.write(self.style.WARNING(f"Database temporarily unavailable: {db_exc}. Retrying in 3s..."))
                if once:
                    return
                time.sleep(3)
                continue
            if job:
                self.stdout.write(f"Executing AnalysisRun {job.analysis_run_id} (attempt {job.attempts}/{job.max_attempts})...")
                try:
                    run = execute_analysis_run(str(job.analysis_run_id))
                    job.status = AnalysisJob.STATUS_FAILED if run.status == AnalysisRun.STATUS_FAILED else AnalysisJob.STATUS_COMPLETED
                    job.heartbeat_at = timezone.now()
                    job.save(update_fields=["status", "heartbeat_at", "updated_at"])
                    self.stdout.write(self.style.SUCCESS(f"Finished AnalysisRun {run.id} -> {run.status}"))
                except Exception as exc:
                    job.last_error = str(exc)[:1000]
                    if job.attempts < job.max_attempts:
                        job.status = AnalysisJob.STATUS_PENDING
                        job.next_attempt_at = timezone.now() + timedelta(seconds=15 * (2 ** (job.attempts - 1)))
                    else:
                        job.status = AnalysisJob.STATUS_FAILED
                        job.analysis_run.status = AnalysisRun.STATUS_FAILED
                        job.analysis_run.error_message = job.last_error
                        job.analysis_run.completed_at = timezone.now()
                        job.analysis_run.save(update_fields=["status", "error_message", "completed_at"])
                    job.save(update_fields=["status", "next_attempt_at", "last_error", "updated_at"])
                    self.stderr.write(self.style.ERROR(f"Job {job.id} error: {exc}"))
                if once:
                    return
            else:
                if once:
                    self.stdout.write("No pending analysis jobs.")
                    return
                time.sleep(interval)
