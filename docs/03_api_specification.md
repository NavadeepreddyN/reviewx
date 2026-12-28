# ReviewX — REST API Specification (Phase 0)

Base URL: `/api/v1/`
Documentation: OpenAPI 3.0 generated via `drf-spectacular` at `/api/schema/`, Swagger UI at `/api/docs/`, Redoc at `/api/redoc/` (staff/dev-enabled).

---

## 1. Authentication, Security & Envelopes

### Authentication Strategy
- **HttpOnly, Secure (in prod), `SameSite=Lax` JWT Cookies** issued via DRF (`access_token` short-lived 15 min, `refresh_token` 7 days rotated & blacklisted on logout) **OR** Django CSRF-protected sessions.
- **Recommended**: **HttpOnly Cookie JWT + Double-Submit CSRF token** for mutating requests (`POST`, `PUT`, `PATCH`, `DELETE`). Zero auth tokens are ever stored in `localStorage` or `sessionStorage`.
- **Organization context**: Org-scoped routes include `/orgs/{org_slug}/...` so authorization is explicit, bookmarkable, and immune to hidden header drift.

### Standard Pagination Envelope (Cursor or Page-Number)
```json
{
  "count": 124,
  "next": "/api/v1/orgs/acme/findings/?page=2&page_size=25",
  "previous": null,
  "results": [ ]
}
```
Default `page_size=25`, max `page_size=100`.

### Standard Error Envelope
```json
{
  "error": {
    "code": "validation_error",
    "message": "Suppression reason is required when suppressing a finding.",
    "details": { "suppression_reason": ["This field is required."] },
    "request_id": "req_01J..."
  }
}
```

### Role-Based Access Control (RBAC) Matrix
| Capability | Owner | Admin | Developer | Reviewer | Read-only |
| :--- | :---: | :---: | :---: | :---: | :---: |
| View dashboards, repos, PRs, findings, analytics | ✓ | ✓ | ✓ | ✓ | ✓ |
| Create/update findings assignment, resolve, reopen | ✓ | ✓ | ✓ | ✓ | — |
| Suppress findings (reason required) | ✓ | ✓ | — | ✓ | — |
| Trigger manual PR/repo analysis | ✓ | ✓ | ✓ | ✓ | — |
| Upload CI test/coverage/SARIF reports | ✓ | ✓ | ✓ | — | — |
| Connect GitHub / import repos / configure webhooks | ✓ | ✓ | — | — | — |
| Manage custom rules | ✓ | ✓ | ✓ | — | — |
| Manage members & roles | ✓ | ✓ (non-owner) | — | — | — |
| Delete organization / transfer ownership | ✓ | — | — | — | — |

---

## 2. Endpoints by Django App

### 2.1 `accounts` — Authentication & Profiles
| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/auth/csrf/` | Public | Set CSRF cookie for SPA bootstrap |
| `POST` | `/api/v1/auth/register/` | Public | Create user account (rate-limited) |
| `POST` | `/api/v1/auth/login/` | Public | Authenticate, set HttpOnly cookies |
| `POST` | `/api/v1/auth/logout/` | Auth | Blacklist refresh token, clear cookies |
| `POST` | `/api/v1/auth/refresh/` | Cookie | Rotate access token cookie |
| `POST` | `/api/v1/auth/password-reset/request/` | Public | Send password reset link (non-enumerating 200) |
| `POST` | `/api/v1/auth/password-reset/confirm/` | Public | Validate token hash, update password |
| `GET` / `PATCH` | `/api/v1/auth/me/` | Auth | Read/update current user profile |
| `POST` | `/api/v1/auth/change-password/` | Auth | Verify current password, update |

### 2.2 `organizations` — Orgs, Members & Invitations
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` / `POST` | `/api/v1/orgs/` | Auth | List user's orgs / create org (creator → `owner`) |
| `GET` / `PATCH` / `DELETE` | `/api/v1/orgs/{org_slug}/` | Member / Admin / Owner | View, update settings, delete org |
| `GET` | `/api/v1/orgs/{org_slug}/members/` | Member | List members & roles |
| `PATCH` / `DELETE` | `/api/v1/orgs/{org_slug}/members/{member_id}/` | Admin/Owner | Update role or remove member (cannot remove last owner) |
| `GET` / `POST` | `/api/v1/orgs/{org_slug}/invitations/` | Admin/Owner | List / create member invitations |
| `DELETE` | `/api/v1/orgs/{org_slug}/invitations/{invite_id}/` | Admin/Owner | Revoke pending invitation |
| `POST` | `/api/v1/invitations/accept/` | Auth | Accept invitation using token |

### 2.3 `integrations` — GitHub, Webhooks, Dependency APIs & AI Health
| Method | Path | Auth / Role | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/integrations/github/webhooks/` | HMAC-SHA256 | Public receiver; verifies `X-Hub-Signature-256`, deduplicates `X-GitHub-Delivery`, enqueues `AnalysisJob`, returns `202` |
| `GET` / `POST` | `/api/v1/orgs/{org_slug}/integrations/github/` | Admin/Owner | List / connect GitHub token (encrypted at rest; masked response) |
| `POST` | `/api/v1/orgs/{org_slug}/integrations/github/{conn_id}/verify/` | Admin/Owner | Validate token scopes & rate-limit status |
| `DELETE` | `/api/v1/orgs/{org_slug}/integrations/github/{conn_id}/` | Admin/Owner | Revoke/remove connection |
| `GET` | `/api/v1/orgs/{org_slug}/integrations/github/{conn_id}/available-repos/` | Admin/Owner | Fetch accessible GitHub repos for import |
| `GET` | `/api/v1/orgs/{org_slug}/integrations/status/` | Member | Real status of GitHub, SonarQube, OSV, deps.dev, AI provider (enabled/model/key-configured boolean—**never** keys), local analyzer availability |
| `GET` | `/api/v1/orgs/{org_slug}/integrations/webhooks/` | Admin/Owner | Recent `WebhookEvent` delivery log & signature status |

### 2.4 `repositories` — Repository Management
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/orgs/{org_slug}/repos/` | Member | Paginated list with latest run status, health, language |
| `POST` | `/api/v1/orgs/{org_slug}/repos/import/` | Admin/Owner | Import GitHub repo, sync metadata, optionally register webhook |
| `GET` / `PATCH` / `DELETE` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/` | Member / Admin | Details, update `ai_review_enabled`, `auto_analyze_prs`, `analysis_config` |
| `POST` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/sync/` | Developer+ | Refresh branches, languages, open PRs from GitHub |
| `GET` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/branches/` | Member | List tracked branches |
| `GET` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/permissions/` | Admin/Owner | List repo-level permission overrides |
| `PUT` / `DELETE` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/permissions/{user_id}/` | Admin/Owner | Set or remove override |

### 2.5 `pull_requests` — Pull Request Intelligence & Diffs
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/orgs/{org_slug}/prs/` | Member | Org-wide PR feed (filters: `repo`, `state`, `author`, `search`) |
| `GET` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/prs/` | Member | Repo-specific PR list |
| `GET` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/prs/{pr_number}/` | Member | PR metadata, latest analysis summary, risk breakdown |
| `GET` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/prs/{pr_number}/commits/` | Member | Ordered commit list |
| `GET` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/prs/{pr_number}/files/` | Member | Changed files with patches & inline finding counts |
| `GET` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/prs/{pr_number}/findings/` | Member | Findings & AI suggestions scoped to latest/selected commit SHA |
| `POST` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/prs/{pr_number}/analyze/` | Reviewer+ | Queue fresh `AnalysisRun` (`202 Accepted`) |

### 2.6 `analysis` — Runs, Tool Logs & AI Reviews
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/orgs/{org_slug}/analysis-runs/` | Member | List runs (filters: `repo`, `pr`, `status`, `trigger_type`) |
| `GET` | `/api/v1/orgs/{org_slug}/analysis-runs/{run_id}/` | Member | Full run details, risk breakdown, GitHub Check status |
| `GET` | `/api/v1/orgs/{org_slug}/analysis-runs/{run_id}/tools/` | Member | `ToolExecution` status per analyzer (including `unavailable`/`failed`) |
| `GET` | `/api/v1/orgs/{org_slug}/analysis-runs/{run_id}/ai-reviews/` | Member | `AIReview` metadata, model, status, rejected-item count, summary |
| `POST` | `/api/v1/orgs/{org_slug}/analysis-runs/{run_id}/cancel/` | Developer+ | Cancel queued run |
| `POST` | `/api/v1/orgs/{org_slug}/analysis-runs/{run_id}/retry-check/` | Developer+ | Re-publish GitHub Check Run without re-scanning |

### 2.7 `code_quality` — Quality Metrics & Hotspots
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/orgs/{org_slug}/quality/overview/` | Member | Complexity, maintainability, smells, duplication across real measured runs |
| `GET` | `/api/v1/orgs/{org_slug}/quality/metrics/` | Member | Time-series `QualityMetric` records (`repo`, `metric_name`, `from`, `to`) |
| `GET` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/quality/files/` | Member | File-level complexity & smell rankings |

### 2.8 `security` — Vulnerabilities, Dependencies & SARIF Import
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/orgs/{org_slug}/security/overview/` | Member | Open CVEs/GHSAs, secret detections, SAST counts, severity distribution |
| `GET` | `/api/v1/orgs/{org_slug}/security/vulnerabilities/` | Member | Filterable `SecurityVulnerability` table (`vuln_type`, `severity`, `repo`, `ecosystem`, `has_fix`) |
| `GET` | `/api/v1/orgs/{org_slug}/security/dependencies/` | Member | Package inventory enriched via OSV & deps.dev (versions, licenses, advisories) |
| `POST` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/security/sarif/` | Developer+ | Ingest CodeQL / external SARIF 2.1.0 report (`max 10 MB`) |

### 2.9 `testing_intelligence` — Real Test & Coverage Ingestion
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/orgs/{org_slug}/testing/overview/` | Member | Latest ingested pass/fail/coverage status (explicit `no_data` state when nothing uploaded) |
| `GET` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/testing/runs/` | Member | Test run history |
| `POST` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/testing/ingest/` | Developer+ | Upload multipart JUnit XML / pytest JSON / Cobertura / LCOV report |
| `GET` | `/api/v1/orgs/{org_slug}/repos/{repo_id}/testing/coverage/{report_id}/files/` | Member | Per-file coverage & missing lines |

### 2.10 `findings` — Unified Findings Lifecycle
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/orgs/{org_slug}/findings/` | Member | Search & filter (`repo`, `severity`, `status`, `source_type`, `category`, `tool`, `assignee`, `is_verified`, `q`) |
| `GET` | `/api/v1/orgs/{org_slug}/findings/{finding_id}/` | Member | Finding detail + occurrence history + audit timeline |
| `PATCH` | `/api/v1/orgs/{org_slug}/findings/{finding_id}/assign/` | Reviewer+ | Assign/unassign finding to org member |
| `POST` | `/api/v1/orgs/{org_slug}/findings/{finding_id}/resolve/` | Reviewer+ | Mark resolved with optional note |
| `POST` | `/api/v1/orgs/{org_slug}/findings/{finding_id}/suppress/` | Reviewer/Admin/Owner | Suppress with **mandatory** `suppression_reason` |
| `POST` | `/api/v1/orgs/{org_slug}/findings/{finding_id}/reopen/` | Reviewer+ | Reopen resolved/suppressed finding |

### 2.11 `analytics` — Engineering Intelligence
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/orgs/{org_slug}/analytics/dashboard/` | Member | Single consolidated payload for Dashboard (no duplicate endpoints/cards) |
| `GET` | `/api/v1/orgs/{org_slug}/analytics/trends/` | Member | Real time-series quality & security trend points (`window=7d|30d|90d`) |
| `GET` | `/api/v1/orgs/{org_slug}/analytics/pr-metrics/` | Member | Avg analysis duration, PR review throughput, risk distribution |
| `GET` | `/api/v1/orgs/{org_slug}/analytics/resolution/` | Member | Findings opened vs resolved, MTTR |
| `GET` | `/api/v1/orgs/{org_slug}/analytics/hotspots/` | Member | Most problematic files ranked by open critical/high findings & occurrences |

### 2.12 `custom_rules` — Organization Rules
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` / `POST` | `/api/v1/orgs/{org_slug}/rules/` | Member / Dev+ | List / create custom rule (validates regex safety against ReDoS) |
| `GET` / `PATCH` / `DELETE` | `/api/v1/orgs/{org_slug}/rules/{rule_id}/` | Member / Dev+ | View / edit / delete rule |
| `POST` | `/api/v1/orgs/{org_slug}/rules/{rule_id}/toggle/` | Developer+ | Enable or disable rule |
| `GET` | `/api/v1/orgs/{org_slug}/rules/{rule_id}/executions/` | Member | Execution history |

### 2.13 `notifications` — In-App Activity Alerts
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/orgs/{org_slug}/notifications/` | Member | Current user's notifications (`unread_only`, cursor) |
| `GET` | `/api/v1/orgs/{org_slug}/notifications/unread-count/` | Member | Lightweight polling endpoint |
| `POST` | `/api/v1/orgs/{org_slug}/notifications/{notif_id}/read/` | Member | Mark single read |
| `POST` | `/api/v1/orgs/{org_slug}/notifications/read-all/` | Member | Mark all read |

### 2.14 `audit` — Immutable Audit Log
| Method | Path | Role | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/orgs/{org_slug}/audit-events/` | Admin/Owner | Filterable immutable event trail (`actor`, `action`, `target_type`, `from`, `to`) |

---

## 3. Rate Limiting & Operational Hardening
- DRF throttling scopes: `auth` (10/min per IP), `webhook` (120/min per repo), `manual_analysis` (10/min per user), `upload` (20/min per user), `api_default` (180/min per user).
- Strict request payload caps (`DATA_UPLOAD_MAX_MEMORY_SIZE = 12 MB` for SARIF/coverage uploads; standard JSON endpoints capped at `1 MB`).
- Explicit CORS allowlist (`CORS_ALLOWED_ORIGINS` with `CORS_ALLOW_CREDENTIALS = True`).
