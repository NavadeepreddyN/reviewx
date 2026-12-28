"""Synchronization services connecting GitHub REST API data into PostgreSQL."""
from datetime import datetime, timezone as dt_timezone
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.integrations.github_client import GitHubClient, detect_language_from_path
from apps.pull_requests.models import ChangedFile, PullRequest, PullRequestCommit
from .models import Repository, RepositoryBranch

MAX_PATCH_CHARS = 65536

_GH_FILE_STATUS_MAP = {
    "added": ChangedFile.STATUS_ADDED,
    "modified": ChangedFile.STATUS_MODIFIED,
    "removed": ChangedFile.STATUS_DELETED,
    "renamed": ChangedFile.STATUS_RENAMED,
}


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    dt = parse_datetime(value)
    if dt and timezone.is_naive(dt):
        return timezone.make_aware(dt, dt_timezone.utc)
    return dt


def _derive_pr_state(gh_pr: dict) -> str:
    if gh_pr.get("merged_at") or gh_pr.get("merged"):
        return PullRequest.STATE_MERGED
    if gh_pr.get("state") == "closed":
        return PullRequest.STATE_CLOSED
    return PullRequest.STATE_OPEN


@transaction.atomic
def import_or_update_repository(org, connection, user, gh_repo: dict, languages: dict, branches: list[dict]) -> Repository:
    full_name = gh_repo["full_name"]
    defaults = {
        "github_connection": connection,
        "github_repo_id": gh_repo["id"],
        "name": gh_repo.get("name") or full_name.split("/")[-1],
        "description": gh_repo.get("description") or "",
        "html_url": gh_repo.get("html_url") or "",
        "default_branch": gh_repo.get("default_branch") or "main",
        "visibility": Repository.VISIBILITY_PRIVATE if gh_repo.get("private") else Repository.VISIBILITY_PUBLIC,
        "primary_language": gh_repo.get("language") or "",
        "languages": languages or {},
        "last_synced_at": timezone.now(),
    }
    repo, created = Repository.objects.update_or_create(
        organization=org,
        full_name=full_name,
        defaults=defaults,
    )
    if created and user:
        repo.created_by = user
        repo.save(update_fields=["created_by"])

    _sync_branches(repo, branches)
    return repo


def _sync_branches(repo: Repository, branches: list[dict]) -> None:
    seen_names = set()
    for br in branches or []:
        name = br.get("name")
        if not name:
            continue
        seen_names.add(name)
        commit_info = br.get("commit") or {}
        RepositoryBranch.objects.update_or_create(
            repository=repo,
            name=name,
            defaults={
                "head_sha": commit_info.get("sha") or "",
                "is_protected": bool(br.get("protected", False)),
                "is_default": name == repo.default_branch,
            },
        )
    if seen_names:
        repo.branches.exclude(name__in=seen_names).delete()


def sync_repository_metadata(repo: Repository, client: GitHubClient) -> Repository:
    gh_repo = client.get_repository(repo.full_name)
    languages = client.get_languages(repo.full_name)
    branches = client.list_branches(repo.full_name)
    return import_or_update_repository(repo.organization, repo.github_connection, repo.created_by, gh_repo, languages, branches)


@transaction.atomic
def upsert_pull_request_from_payload(repo: Repository, gh_pr: dict) -> PullRequest:
    number = int(gh_pr["number"])
    user_info = gh_pr.get("user") or {}
    base_info = gh_pr.get("base") or {}
    head_info = gh_pr.get("head") or {}

    pr, _ = PullRequest.objects.update_or_create(
        repository=repo,
        number=number,
        defaults={
            "github_pr_id": gh_pr.get("id"),
            "title": (gh_pr.get("title") or f"PR #{number}")[:300],
            "description": gh_pr.get("body") or "",
            "state": _derive_pr_state(gh_pr),
            "draft": bool(gh_pr.get("draft", False)),
            "author_login": user_info.get("login") or "",
            "author_avatar_url": user_info.get("avatar_url") or "",
            "html_url": gh_pr.get("html_url") or "",
            "base_branch": base_info.get("ref") or "",
            "head_branch": head_info.get("ref") or "",
            "head_sha": head_info.get("sha") or "",
            "additions": int(gh_pr.get("additions") or 0),
            "deletions": int(gh_pr.get("deletions") or 0),
            "changed_files_count": int(gh_pr.get("changed_files") or 0),
            "commits_count": int(gh_pr.get("commits") or 0),
            "merged_at": _parse_iso(gh_pr.get("merged_at")),
            "github_created_at": _parse_iso(gh_pr.get("created_at")),
            "github_updated_at": _parse_iso(gh_pr.get("updated_at")),
        },
    )
    return pr


def sync_single_pull_request(repo: Repository, client: GitHubClient, pr_number: int) -> PullRequest:
    """Fetch full PR metadata, commits, and changed files from GitHub."""
    gh_pr = client.get_pull_request(repo.full_name, pr_number)
    commits = client.list_pr_commits(repo.full_name, pr_number)
    files = client.list_pr_files(repo.full_name, pr_number)

    with transaction.atomic():
        pr = upsert_pull_request_from_payload(repo, gh_pr)
        for item in commits:
            sha = item.get("sha")
            if not sha:
                continue
            commit_obj = item.get("commit") or {}
            commit_author = commit_obj.get("author") or {}
            gh_author = item.get("author") or {}
            PullRequestCommit.objects.update_or_create(
                pull_request=pr,
                sha=sha,
                defaults={
                    "message": commit_obj.get("message") or "",
                    "author_login": gh_author.get("login") or "",
                    "author_name": commit_author.get("name") or "",
                    "html_url": item.get("html_url") or "",
                    "committed_at": _parse_iso(commit_author.get("date")),
                },
            )

        if pr.head_sha:
            total_add = 0
            total_del = 0
            for f in files:
                file_path = f.get("filename")
                if not file_path:
                    continue
                raw_patch = f.get("patch") or ""
                truncated = len(raw_patch) > MAX_PATCH_CHARS
                patch = raw_patch[:MAX_PATCH_CHARS] if truncated else raw_patch
                additions = int(f.get("additions") or 0)
                deletions = int(f.get("deletions") or 0)
                total_add += additions
                total_del += deletions
                ChangedFile.objects.update_or_create(
                    pull_request=pr,
                    head_sha=pr.head_sha,
                    file_path=file_path[:500],
                    defaults={
                        "previous_filename": (f.get("previous_filename") or "")[:500],
                        "status": _GH_FILE_STATUS_MAP.get(f.get("status", "modified"), ChangedFile.STATUS_MODIFIED),
                        "language": detect_language_from_path(file_path),
                        "additions": additions,
                        "deletions": deletions,
                        "changes": int(f.get("changes") or (additions + deletions)),
                        "blob_url": f.get("blob_url") or "",
                        "patch": patch,
                        "patch_truncated": truncated,
                    },
                )
            if not pr.additions and not pr.deletions and (total_add or total_del):
                pr.additions = total_add
                pr.deletions = total_del
                pr.save(update_fields=["additions", "deletions"])
        return pr


def sync_repository_pull_requests(repo: Repository, client: GitHubClient, limit: int = 20) -> int:
    gh_prs = client.list_pull_requests(repo.full_name, state="all", per_page=min(limit, 50))
    synced = 0
    for gh_pr in gh_prs[:limit]:
        number = gh_pr.get("number")
        if number is None:
            continue
        sync_single_pull_request(repo, client, int(number))
        synced += 1
    repo.last_synced_at = timezone.now()
    repo.save(update_fields=["last_synced_at"])
    return synced
