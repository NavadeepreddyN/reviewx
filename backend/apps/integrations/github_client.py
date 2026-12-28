"""Rate-limit-aware GitHub REST API client (strictly outbound from Django)."""
import hashlib
import hmac
import logging
from typing import Any
import requests

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"
DEFAULT_TIMEOUT = 15


class GitHubAPIError(Exception):
    def __init__(self, message: str, status_code: int = 502, code: str = "github_error", retry_after: int | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.retry_after = retry_after


class GitHubAuthError(GitHubAPIError):
    def __init__(self, message: str = "GitHub authentication failed. Check token validity and scopes."):
        super().__init__(message, status_code=401, code="github_auth_failed")


class GitHubRateLimitError(GitHubAPIError):
    def __init__(self, message: str = "GitHub API rate limit exceeded.", retry_after: int | None = None):
        super().__init__(message, status_code=429, code="github_rate_limited", retry_after=retry_after)


def verify_webhook_signature(raw_body: bytes, signature_header: str, secret: str) -> bool:
    """Verify GitHub X-Hub-Signature-256 header using constant-time HMAC-SHA256 comparison."""
    if not raw_body or not signature_header or not secret:
        return False
    if not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def detect_language_from_path(file_path: str) -> str:
    """Identify programming/config language from a repository file path."""
    lower = (file_path or "").lower()
    if lower.endswith((".py", ".pyi")):
        return "Python"
    if lower.endswith((".js", ".mjs", ".cjs")):
        return "JavaScript"
    if lower.endswith(".jsx"):
        return "JSX"
    if lower.endswith(".ts"):
        return "TypeScript"
    if lower.endswith(".tsx"):
        return "TSX"
    if lower.endswith(".json"):
        return "JSON"
    if lower.endswith((".yml", ".yaml")):
        return "YAML"
    if lower.endswith(".toml"):
        return "TOML"
    if lower.endswith(".css"):
        return "CSS"
    if lower.endswith((".html", ".htm")):
        return "HTML"
    if lower.endswith(".md"):
        return "Markdown"
    if lower.endswith(".sql"):
        return "SQL"
    if lower.endswith(".sh"):
        return "Shell"
    if lower.endswith(".go"):
        return "Go"
    if lower.endswith(".java"):
        return "Java"
    if lower.endswith((".txt", ".cfg", ".ini")):
        return "Text"
    return "Other"


class GitHubClient:
    """Minimal, safe GitHub REST v3 client supporting PAT and GitHub App installation tokens."""

    def __init__(self, token: str, base_url: str = GITHUB_API_BASE, timeout: int = DEFAULT_TIMEOUT):
        if not token:
            raise GitHubAuthError("GitHub access token is required.")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "ReviewX-Platform/1.0",
            }
        )
        self.last_rate_limit_remaining: int | None = None
        self.last_rate_limit_reset: str | None = None

    def _request(self, method: str, path: str, params: dict | None = None, json_body: dict | None = None) -> tuple[Any, dict]:
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        try:
            resp = self.session.request(method, url, params=params, json=json_body, timeout=self.timeout)
        except requests.Timeout as exc:
            raise GitHubAPIError("GitHub API request timed out.", status_code=504, code="github_timeout") from exc
        except requests.RequestException as exc:
            raise GitHubAPIError("Unable to reach GitHub API.", status_code=502, code="github_network_error") from exc

        remaining = resp.headers.get("X-RateLimit-Remaining")
        if remaining is not None and remaining.isdigit():
            self.last_rate_limit_remaining = int(remaining)
        self.last_rate_limit_reset = resp.headers.get("X-RateLimit-Reset")

        if resp.status_code == 401:
            raise GitHubAuthError()
        if resp.status_code in (403, 429):
            retry_after = None
            raw_retry = resp.headers.get("Retry-After")
            if raw_retry and raw_retry.isdigit():
                retry_after = int(raw_retry)
            if resp.status_code == 429 or remaining == "0" or "rate limit" in resp.text.lower():
                raise GitHubRateLimitError(retry_after=retry_after)
            raise GitHubAPIError(
                "GitHub denied access to this resource. Verify token scopes.",
                status_code=403,
                code="github_forbidden",
            )
        if resp.status_code == 404:
            raise GitHubAPIError("GitHub resource not found.", status_code=404, code="github_not_found")
        if resp.status_code >= 400:
            raise GitHubAPIError(
                f"GitHub API returned HTTP {resp.status_code}.",
                status_code=502,
                code="github_upstream_error",
            )

        if resp.status_code == 204 or not resp.content:
            return None, dict(resp.headers)
        try:
            return resp.json(), dict(resp.headers)
        except ValueError as exc:
            raise GitHubAPIError("GitHub returned malformed JSON.", status_code=502, code="github_bad_response") from exc

    def verify_token(self) -> dict:
        user, headers = self._request("GET", "/user")
        raw_scopes = headers.get("X-OAuth-Scopes", "")
        scopes = [s.strip() for s in raw_scopes.split(",") if s.strip()]
        return {
            "login": user.get("login", ""),
            "name": user.get("name") or user.get("login", ""),
            "avatar_url": user.get("avatar_url", ""),
            "scopes": scopes,
            "rate_limit_remaining": self.last_rate_limit_remaining,
            "rate_limit_reset": self.last_rate_limit_reset,
        }

    def list_repositories(self, per_page: int = 50, page: int = 1) -> list[dict]:
        data, _ = self._request(
            "GET",
            "/user/repos",
            params={"sort": "updated", "direction": "desc", "per_page": min(per_page, 100), "page": page},
        )
        return data if isinstance(data, list) else []

    def get_repository(self, full_name: str) -> dict:
        data, _ = self._request("GET", f"/repos/{full_name}")
        return data

    def get_languages(self, full_name: str) -> dict:
        data, _ = self._request("GET", f"/repos/{full_name}/languages")
        return data if isinstance(data, dict) else {}

    def list_branches(self, full_name: str, per_page: int = 50) -> list[dict]:
        data, _ = self._request("GET", f"/repos/{full_name}/branches", params={"per_page": min(per_page, 100)})
        return data if isinstance(data, list) else []

    def list_pull_requests(self, full_name: str, state: str = "all", per_page: int = 30) -> list[dict]:
        data, _ = self._request(
            "GET",
            f"/repos/{full_name}/pulls",
            params={"state": state, "sort": "updated", "direction": "desc", "per_page": min(per_page, 100)},
        )
        return data if isinstance(data, list) else []

    def get_pull_request(self, full_name: str, number: int) -> dict:
        data, _ = self._request("GET", f"/repos/{full_name}/pulls/{number}")
        return data

    def list_pr_commits(self, full_name: str, number: int, per_page: int = 50) -> list[dict]:
        data, _ = self._request(
            "GET",
            f"/repos/{full_name}/pulls/{number}/commits",
            params={"per_page": min(per_page, 100)},
        )
        return data if isinstance(data, list) else []

    def list_pr_files(self, full_name: str, number: int, per_page: int = 100) -> list[dict]:
        data, _ = self._request(
            "GET",
            f"/repos/{full_name}/pulls/{number}/files",
            params={"per_page": min(per_page, 100)},
        )
        return data if isinstance(data, list) else []

    def create_webhook(self, full_name: str, webhook_url: str, secret: str) -> dict:
        payload = {
            "name": "web",
            "active": True,
            "events": ["pull_request", "push"],
            "config": {
                "url": webhook_url,
                "content_type": "json",
                "secret": secret,
                "insecure_ssl": "0",
            },
        }
        data, _ = self._request("POST", f"/repos/{full_name}/hooks", json_body=payload)
        return data

    def get_file_content(self, full_name: str, file_path: str, ref: str, max_bytes: int = 262144) -> str | None:
        """Retrieve a single file blob via GitHub Contents API safely (never clones or executes repo code)."""
        import base64

        data, _ = self._request("GET", f"/repos/{full_name}/contents/{file_path.lstrip('/')}", params={"ref": ref})
        if not isinstance(data, dict):
            return None
        if int(data.get("size") or 0) > max_bytes:
            return None
        if data.get("encoding") == "base64" and data.get("content"):
            try:
                return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
            except (ValueError, UnicodeDecodeError):
                return None
        return None

    def list_repo_tree_paths(self, full_name: str, ref: str, max_items: int = 80) -> list[str]:
        """List repository blob paths on a branch via Git Trees API (no clone or execution)."""
        data, _ = self._request("GET", f"/repos/{full_name}/git/trees/{ref}", params={"recursive": "1"})
        if not isinstance(data, dict):
            return []
        supported_suffixes = (".py", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".html", ".htm", ".css", ".scss")
        manifest_names = {"requirements.txt", "package.json", "package-lock.json"}
        paths: list[str] = []
        for item in data.get("tree") or []:
            if item.get("type") != "blob":
                continue
            path = str(item.get("path") or "")
            lower = path.lower()
            if any(skip in lower for skip in ("node_modules/", ".venv/", "venv/", "__pycache__/", "dist/", "build/", ".git/")):
                continue
            basename = lower.rsplit("/", 1)[-1]
            if lower.endswith(supported_suffixes) or basename in manifest_names or (basename.startswith("requirements") and basename.endswith(".txt")):
                paths.append(path)
                if len(paths) >= max_items:
                    break
        return paths

    def create_check_run(
        self,
        full_name: str,
        head_sha: str,
        name: str,
        conclusion: str,
        title: str,
        summary: str,
        annotations: list[dict] | None = None,
    ) -> dict:
        """Publish a completed GitHub Check Run (capped at 50 annotations per GitHub REST limit)."""
        output = {
            "title": title[:200],
            "summary": summary[:60000],
        }
        if annotations:
            output["annotations"] = annotations[:50]
        payload = {
            "name": name,
            "head_sha": head_sha,
            "status": "completed",
            "conclusion": conclusion,
            "output": output,
        }
        data, _ = self._request("POST", f"/repos/{full_name}/check-runs", json_body=payload)
        return data

