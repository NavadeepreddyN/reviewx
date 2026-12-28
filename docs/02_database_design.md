# ReviewX — PostgreSQL Database Design (Phase 0)

All primary application state, queue coordination, analysis provenance, and immutable audit history live in **PostgreSQL** (`>= 16`). Every tenant-owned table enforces strict referential integrity, explicit foreign keys, unique constraints, and organization isolation.

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    User ||--o{ OrganizationMember : "belongs to"
    Organization ||--o{ OrganizationMember : "has"
    Organization ||--o{ OrganizationInvitation : "sends"
    Organization ||--o{ GitHubConnection : "owns"
    Organization ||--o{ Repository : "owns"
    Organization ||--o{ CustomRule : "defines"
    Organization ||--o{ AuditEvent : "records"

    GitHubConnection ||--o{ Repository : "imports"
    Repository ||--o{ RepositoryPermission : "grants"
    User ||--o{ RepositoryPermission : "receives"
    Repository ||--o{ PullRequest : "contains"
    Repository ||--o{ WebhookEvent : "receives"
    Repository ||--o{ AnalysisRun : "executes"
    Repository ||--o{ Finding : "tracks"
    Repository ||--o{ TestRun : "ingests"

    PullRequest ||--o{ PullRequestCommit : "has"
    PullRequest ||--o{ ChangedFile : "modifies"
    PullRequest ||--o{ AnalysisRun : "triggers"

    AnalysisRun ||--|| AnalysisJob : "scheduled by"
    AnalysisRun ||--o{ ToolExecution : "runs"
    AnalysisRun ||--o{ FindingOccurrence : "detects"
    AnalysisRun ||--o{ AIReview : "produces"
    AnalysisRun ||--o{ QualityMetric : "measures"
    AnalysisRun ||--o{ SecurityVulnerability : "identifies"
    AnalysisRun ||--o{ CustomRuleExecution : "evaluates"

    Finding ||--o{ FindingOccurrence : "seen in"
    Finding }o--o| User : "assigned to"
    CustomRule ||--o{ CustomRuleExecution : "logged in"

    TestRun ||--o{ CoverageReport : "includes"
    CoverageReport ||--o{ CoverageFile : "breaks down"

    User ||--o{ Notification : "receives"
    Organization ||--o{ Notification : "scopes"
```

---

## 2. Core Conventions

- **Primary Keys**: `UUID` (`uuid.uuid4`) across all externally exposed entities to prevent enumeration attacks across organizations.
- **Timestamps**: `created_at` and `updated_at` as `TIMESTAMPTZ` (UTC).
- **Secrets**: Never stored in plaintext. GitHub tokens and webhook secrets use encrypted text columns (`Fernet` keyed via `FIELD_ENCRYPTION_KEY`) and are write-only/masked in serializers.
- **Flexible Structured Data**: `JSONB` used strictly for variable analyzer metadata, diff hunk descriptors, risk breakdowns, and redacted AI request/response envelopes—never replacing relational foreign keys.
- **Soft Delete vs History**: `AnalysisRun`, `FindingOccurrence`, `WebhookEvent`, `AuditEvent`, and `ToolExecution` are immutable historical records (append-only or status transitions only).

---

## 3. Complete Table Specifications

### A. Identity & Organization Isolation (`accounts`, `organizations`)

#### `users` (`accounts.User`)
Custom Django `AbstractBaseUser` + `PermissionsMixin` authenticating by email.
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `email` | `CITEXT` / `VARCHAR(255)` | `UNIQUE NOT NULL` (case-insensitive via `Lower('email')` unique index) |
| `password` | `VARCHAR(128)` | Argon2 / PBKDF2 Django hash |
| `full_name` | `VARCHAR(150)` | `NOT NULL` |
| `avatar_url` | `URL` | Nullable |
| `job_title` | `VARCHAR(100)` | Blank default |
| `github_username` | `VARCHAR(100)` | Nullable |
| `is_active` | `BOOLEAN` | Default `true` |
| `is_staff` | `BOOLEAN` | Default `false` |
| `email_verified` | `BOOLEAN` | Default `false` |
| `last_login_at` | `TIMESTAMPTZ` | Nullable |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | Indexed |

#### `password_reset_tokens` (`accounts.PasswordResetToken`)
Stores SHA-256 hash of single-use reset token, `expires_at`, `used_at`, FK `user_id`.

#### `organizations` (`organizations.Organization`)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `name` | `VARCHAR(120)` | `NOT NULL` |
| `slug` | `VARCHAR(120)` | `UNIQUE NOT NULL` |
| `description` | `TEXT` | Blank default |
| `settings` | `JSONB` | Default policy (e.g., AI opt-in, default severity thresholds) |
| `created_by_id` | `UUID` | FK → `users.id` (`SET NULL`) |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | |

#### `organization_members` (`organizations.OrganizationMember`)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | FK → `organizations.id` (`CASCADE`) |
| `user_id` | `UUID` | FK → `users.id` (`CASCADE`) |
| `role` | `VARCHAR(20)` | `CHECK IN ('owner','admin','developer','reviewer','readonly')` |
| `joined_at` | `TIMESTAMPTZ` | |
| Unique | | `(organization_id, user_id)` |
| Index | | `(user_id, role)` |

#### `organization_invitations` (`organizations.OrganizationInvitation`)
`id`, `organization_id` (FK), `email`, `role`, `token_hash` (UNIQUE), `invited_by_id` (FK), `status` (`pending|accepted|revoked|expired`), `expires_at`, `accepted_at`. Partial unique index on `(organization_id, Lower(email)) WHERE status = 'pending'`.

---

### B. GitHub Integrations & Repositories (`integrations`, `repositories`)

#### `github_connections` (`integrations.GitHubConnection`)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | FK → `organizations.id` (`CASCADE`) |
| `connection_type` | `VARCHAR(20)` | `'pat' | 'oauth' | 'github_app'` |
| `github_account_login` | `VARCHAR(100)` | `NOT NULL` |
| `github_installation_id` | `BIGINT` | Nullable |
| `access_token_encrypted` | `TEXT` | Fernet-encrypted; never serialized in full |
| `token_last4` | `VARCHAR(8)` | Safe display mask |
| `scopes` | `JSONB` | Granted GitHub scopes |
| `status` | `VARCHAR(20)` | `'active' | 'invalid' | 'revoked'` |
| `last_verified_at` | `TIMESTAMPTZ` | Nullable |
| `connected_by_id` | `UUID` | FK → `users.id` (`SET NULL`) |
| Index | | `(organization_id, status)` |

#### `repositories` (`repositories.Repository`)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | FK → `organizations.id` (`CASCADE`) |
| `github_connection_id` | `UUID` | FK → `github_connections.id` (`SET NULL`) |
| `github_repo_id` | `BIGINT` | `NOT NULL` |
| `owner` | `VARCHAR(100)` | `NOT NULL` |
| `name` | `VARCHAR(150)` | `NOT NULL` |
| `full_name` | `VARCHAR(255)` | `NOT NULL` (e.g., `acme/payments-api`) |
| `description` | `TEXT` | Blank default |
| `default_branch` | `VARCHAR(120)` | Default `'main'` |
| `visibility` | `VARCHAR(20)` | `'public' | 'private' | 'internal'` |
| `primary_language` | `VARCHAR(60)` | Nullable |
| `languages` | `JSONB` | Byte breakdown from GitHub API |
| `branches_snapshot` | `JSONB` | Latest synced branches |
| `html_url` | `URL` | |
| `webhook_id` | `BIGINT` | Nullable |
| `webhook_secret_encrypted` | `TEXT` | Nullable; Fernet-encrypted |
| `ai_review_enabled` | `BOOLEAN` | Default `false` (explicit opt-in) |
| `auto_analyze_prs` | `BOOLEAN` | Default `true` |
| `codeql_eligible` | `BOOLEAN` | Default `false` (honors license eligibility) |
| `analysis_config` | `JSONB` | Per-repo tool toggles, ignore globs |
| `last_synced_at` | `TIMESTAMPTZ` | Nullable |
| `is_archived` | `BOOLEAN` | Default `false` |
| Unique | | `(organization_id, github_repo_id)` |
| Index | | `(organization_id, full_name)`, `(github_repo_id)` |

#### `repository_permissions` (`repositories.RepositoryPermission`)
Fine-grained repo-level overrides on top of organization roles:
`id`, `repository_id` (FK), `user_id` (FK), `permission` (`admin|write|review|read`), `granted_by_id` (FK), `created_at`.
Unique: `(repository_id, user_id)`.

#### `webhook_events` (`integrations.WebhookEvent`)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `delivery_id` | `VARCHAR(100)` | `UNIQUE NOT NULL` (`X-GitHub-Delivery` — strict idempotency) |
| `repository_id` | `UUID` | Nullable FK → `repositories.id` (`SET NULL`) |
| `event_type` | `VARCHAR(60)` | e.g., `pull_request`, `push` |
| `action` | `VARCHAR(60)` | e.g., `opened`, `synchronize`, `closed` |
| `signature_valid` | `BOOLEAN` | `NOT NULL` |
| `payload` | `JSONB` | Redacted/relevant payload snapshot |
| `processing_status` | `VARCHAR(20)` | `'received' | 'processed' | 'ignored' | 'rejected' | 'failed'` |
| `error_message` | `TEXT` | Blank default |
| `received_at` | `TIMESTAMPTZ` | Indexed desc |
| `processed_at` | `TIMESTAMPTZ` | Nullable |

#### `dependency_advisory_cache` (`integrations.DependencyAdvisoryCache`)
Caches Google OSV & deps.dev lookups in PostgreSQL (no Redis required):
`id`, `ecosystem` (`PyPI|npm|...`), `package_name`, `package_version`, `osv_response` (`JSONB`), `deps_dev_response` (`JSONB`), `fetched_at`, `expires_at`.
Unique: `(ecosystem, package_name, package_version)`.

---

### C. Pull Requests & Diffs (`pull_requests`)

#### `pull_requests` (`pull_requests.PullRequest`)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `repository_id` | `UUID` | FK → `repositories.id` (`CASCADE`) |
| `github_pr_id` | `BIGINT` | `NOT NULL` |
| `number` | `INTEGER` | `NOT NULL` |
| `title` | `VARCHAR(300)` | `NOT NULL` |
| `body` | `TEXT` | Blank default |
| `state` | `VARCHAR(20)` | `'open' | 'closed' | 'merged'` |
| `is_draft` | `BOOLEAN` | Default `false` |
| `author_login` | `VARCHAR(100)` | `NOT NULL` |
| `author_avatar_url` | `URL` | Nullable |
| `base_branch` | `VARCHAR(120)` | `NOT NULL` |
| `head_branch` | `VARCHAR(120)` | `NOT NULL` |
| `base_sha` | `CHAR(40)` | `NOT NULL` |
| `head_sha` | `CHAR(40)` | `NOT NULL` |
| `additions` / `deletions` / `changed_files_count` | `INTEGER` | Default `0` (synced from GitHub only) |
| `html_url` | `URL` | |
| `github_created_at` / `github_updated_at` / `merged_at` / `closed_at` | `TIMESTAMPTZ` | |
| Unique | | `(repository_id, number)` |
| Index | | `(repository_id, state, -github_updated_at)` |

#### `pull_request_commits` (`pull_requests.PullRequestCommit`)
`id`, `pull_request_id` (FK), `sha` (`CHAR(40)`), `message`, `author_login`, `author_email`, `committed_at`, `parent_shas` (`JSONB`).
Unique: `(pull_request_id, sha)`.

#### `changed_files` (`pull_requests.ChangedFile`)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `pull_request_id` | `UUID` | FK → `pull_requests.id` (`CASCADE`) |
| `commit_sha` | `CHAR(40)` | Revision this diff belongs to |
| `file_path` | `VARCHAR(1024)` | `NOT NULL` |
| `previous_path` | `VARCHAR(1024)` | Nullable (renames) |
| `status` | `VARCHAR(20)` | `'added' | 'modified' | 'removed' | 'renamed'` |
| `language` | `VARCHAR(60)` | Detected language |
| `additions` / `deletions` | `INTEGER` | |
| `patch` | `TEXT` | Unified diff patch (capped cleanly if huge) |
| `is_binary` | `BOOLEAN` | Default `false` |
| `is_truncated` | `BOOLEAN` | Default `false` |
| Unique | | `(pull_request_id, commit_sha, file_path)` |
| Index | | `(pull_request_id, commit_sha)` |

---

### D. Analysis Orchestration & Queue (`analysis`)

#### `analysis_runs` (`analysis.AnalysisRun`)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Denormalized FK → `organizations.id` (fast isolation) |
| `repository_id` | `UUID` | FK → `repositories.id` (`CASCADE`) |
| `pull_request_id` | `UUID` | Nullable FK → `pull_requests.id` (`CASCADE`) |
| `trigger_type` | `VARCHAR(30)` | `'webhook_pr' | 'webhook_push' | 'manual' | 'reanalysis' | 'sarif_import'` |
| `webhook_event_id` | `UUID` | Nullable FK → `webhook_events.id` |
| `triggered_by_id` | `UUID` | Nullable FK → `users.id` |
| `commit_sha` | `CHAR(40)` | `NOT NULL` |
| `base_sha` | `CHAR(40)` | Nullable |
| `status` | `VARCHAR(20)` | `'queued' | 'running' | 'completed' | 'partial' | 'failed' | 'cancelled'` |
| `detected_languages` | `JSONB` | List of languages found in scope |
| `selected_tools` | `JSONB` | Planned tool registry list |
| `findings_summary` | `JSONB` | Counts by severity & source type (computed from persisted rows) |
| `risk_score` | `SMALLINT` | Nullable `0–100` (verified findings only) |
| `risk_breakdown` | `JSONB` | Exact formula factors for transparency |
| `github_check_run_id` | `BIGINT` | Nullable |
| `github_check_status` | `VARCHAR(20)` | `'pending' | 'published' | 'skipped' | 'failed'` |
| `github_check_error` | `TEXT` | Blank default |
| `failure_reason` | `TEXT` | Blank default |
| `started_at` / `completed_at` / `duration_ms` | `TIMESTAMPTZ` / `INT` | |
| Index | | `(repository_id, -created_at)`, `(pull_request_id, commit_sha)`, `(organization_id, status)` |

#### `analysis_jobs` (`analysis.AnalysisJob`) — PostgreSQL Job Queue
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `analysis_run_id` | `UUID` | `UNIQUE NOT NULL` FK → `analysis_runs.id` (`CASCADE`) |
| `status` | `VARCHAR(20)` | `'pending' | 'running' | 'completed' | 'failed' | 'cancelled'` |
| `priority` | `SMALLINT` | Default `50` (higher runs first) |
| `attempts` | `SMALLINT` | Default `0` |
| `max_attempts` | `SMALLINT` | Default `3` |
| `locked_by` | `VARCHAR(120)` | Worker hostname + PID |
| `locked_at` / `heartbeat_at` | `TIMESTAMPTZ` | Stale lock detection |
| `next_attempt_at` | `TIMESTAMPTZ` | Default `NOW()` |
| `last_error` | `TEXT` | Blank default |
| Partial Index | | `(priority DESC, created_at ASC) WHERE status = 'pending'` |

#### `tool_executions` (`analysis.ToolExecution`)
Tracks every single analyzer invoked within a run—never silently drops errors or missing tools:
`id`, `analysis_run_id` (FK), `tool_name` (`ruff|bandit|radon|eslint|semgrep_ce|sonarqube|codeql|osv|deps_dev|secret_scanner|custom_rules|ai_review`), `tool_version`, `status` (`succeeded|failed|unavailable|skipped|rate_limited|timeout`), `duration_ms`, `findings_count`, `stderr_excerpt`, `error_message`, `executed_at`.
Unique: `(analysis_run_id, tool_name)`.

---

### E. Findings, AI Reviews, Quality & Security (`findings`, `code_quality`, `security`)

#### `findings` (`findings.Finding`) — Canonical Deduplicated Issue
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | FK → `organizations.id` |
| `repository_id` | `UUID` | FK → `repositories.id` (`CASCADE`) |
| `fingerprint` | `CHAR(64)` | `NOT NULL` SHA-256 deterministic identity |
| `rule_id` | `VARCHAR(150)` | e.g., `B101`, `E501`, `OSV-GHSA-...`, `ai.logic.null_deref` |
| `title` | `VARCHAR(255)` | `NOT NULL` |
| `description` | `TEXT` | `NOT NULL` |
| `category` | `VARCHAR(40)` | `'security' | 'bug' | 'code_smell' | 'complexity' | 'duplication' | 'dependency' | 'secret' | 'maintainability' | 'performance' | 'style' | 'custom_rule'` |
| `source_type` | `VARCHAR(30)` | `'static_analyzer' | 'security_scanner' | 'ai_suggestion' | 'custom_rule'` |
| `primary_tool` | `VARCHAR(50)` | e.g., `bandit`, `ruff`, `osv`, `groq` |
| `sources` | `JSONB` | Array of all tools that confirmed this finding |
| `is_verified` | `BOOLEAN` | `true` for deterministic scanners; `false` for AI suggestions |
| `severity` | `VARCHAR(15)` | `'critical' | 'high' | 'medium' | 'low' | 'info'` |
| `confidence` | `DECIMAL(3,2)` | Nullable `0.00–1.00` |
| `file_path` | `VARCHAR(1024)` | `NOT NULL` |
| `start_line` / `end_line` | `INTEGER` | Nullable (never invented) |
| `location_verified` | `BOOLEAN` | Default `true` |
| `evidence` | `TEXT` | Relevant snippet or reasoning |
| `remediation` | `TEXT` | Actionable fix guidance |
| `status` | `VARCHAR(20)` | `'open' | 'resolved' | 'suppressed' | 'reopened'` |
| `suppression_reason` | `TEXT` | Required when `status='suppressed'` |
| `assigned_to_id` | `UUID` | Nullable FK → `users.id` |
| `resolved_by_id` | `UUID` | Nullable FK → `users.id` |
| `first_seen_run_id` / `last_seen_run_id` | `UUID` | FK → `analysis_runs.id` |
| `first_seen_at` / `last_seen_at` / `resolved_at` | `TIMESTAMPTZ` | |
| Unique | | `(repository_id, fingerprint)` |
| Indexes | | `(organization_id, status, severity)`, `(repository_id, file_path)`, `(assigned_to_id, status)` |

#### `finding_occurrences` (`findings.FindingOccurrence`) — Revision-Aware Sightings
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `finding_id` | `UUID` | FK → `findings.id` (`CASCADE`) |
| `analysis_run_id` | `UUID` | FK → `analysis_runs.id` (`CASCADE`) |
| `pull_request_id` | `UUID` | Nullable FK → `pull_requests.id` |
| `commit_sha` | `CHAR(40)` | `NOT NULL` |
| `file_path` | `VARCHAR(1024)` | `NOT NULL` |
| `start_line` / `end_line` | `INTEGER` | Nullable |
| `code_snippet` | `TEXT` | Context lines |
| `detected_by_tool` | `VARCHAR(50)` | `NOT NULL` |
| `in_diff_hunk` | `BOOLEAN` | Default `false` |
| `raw_metadata` | `JSONB` | Tool-native rule/CWE/message fields |
| Unique | | `(finding_id, analysis_run_id, detected_by_tool)` |
| Index | | `(analysis_run_id, file_path)`, `(commit_sha)` |

#### `ai_reviews` (`analysis.AIReview`)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `analysis_run_id` | `UUID` | FK → `analysis_runs.id` (`CASCADE`) |
| `provider` | `VARCHAR(30)` | `'groq' | 'gemini'` |
| `model` | `VARCHAR(100)` | Actual model identifier used |
| `status` | `VARCHAR(25)` | `'completed' | 'partial' | 'skipped_disabled' | 'rate_limited' | 'quota_exceeded' | 'timeout' | 'validation_failed' | 'failed'` |
| `summary` | `TEXT` | Concise PR review summary |
| `files_reviewed` | `JSONB` | List of reviewed paths |
| `suggestions_count` | `INTEGER` | Validated suggestions persisted |
| `rejected_items_count` | `INTEGER` | Hallucinated/invalid items dropped |
| `prompt_tokens` / `completion_tokens` | `INTEGER` | Nullable (only when returned by provider) |
| `latency_ms` | `INTEGER` | Nullable |
| `error_message` | `TEXT` | Blank default |
| `created_at` | `TIMESTAMPTZ` | |

#### `quality_metrics` (`code_quality.QualityMetric`)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `analysis_run_id` | `UUID` | FK → `analysis_runs.id` (`CASCADE`) |
| `repository_id` | `UUID` | FK → `repositories.id` (`CASCADE`) |
| `scope` | `VARCHAR(20)` | `'repository' | 'pull_request' | 'file'` |
| `file_path` | `VARCHAR(1024)` | Blank string `''` for run-level metric |
| `metric_name` | `VARCHAR(80)` | e.g., `cyclomatic_complexity`, `maintainability_index`, `code_smells`, `duplication_pct`, `lines_of_code` |
| `metric_value` | `DECIMAL(12,4)` | `NOT NULL` |
| `unit` | `VARCHAR(20)` | e.g., `count`, `score`, `percent`, `lines` |
| `source_tool` | `VARCHAR(40)` | e.g., `radon`, `sonarqube`, `ruff` |
| `measured_at` | `TIMESTAMPTZ` | |
| Unique | | `(analysis_run_id, scope, file_path, metric_name, source_tool)` |
| Index | | `(repository_id, metric_name, -measured_at)` |

#### `security_vulnerabilities` (`security.SecurityVulnerability`)
Specializes dependency (OSV / deps.dev) and high-signal security advisories linked to `Finding`:
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `id` | `UUID` | PK |
| `analysis_run_id` | `UUID` | FK → `analysis_runs.id` (`CASCADE`) |
| `repository_id` | `UUID` | FK → `repositories.id` (`CASCADE`) |
| `finding_id` | `UUID` | Nullable FK → `findings.id` (`SET NULL`) |
| `vuln_type` | `VARCHAR(30)` | `'dependency' | 'sast' | 'secret' | 'codeql'` |
| `advisory_id` | `VARCHAR(100)` | e.g., `GHSA-xxxx`, `CVE-2025-xxxx` |
| `cwe_ids` | `JSONB` | List of CWE IDs |
| `ecosystem` | `VARCHAR(40)` | Nullable (e.g., `PyPI`, `npm`) |
| `package_name` | `VARCHAR(200)` | Nullable |
| `affected_version` | `VARCHAR(80)` | Nullable |
| `fixed_version` | `VARCHAR(80)` | Nullable |
| `license_spdx` | `VARCHAR(80)` | Nullable (from deps.dev) |
| `cvss_score` | `DECIMAL(3,1)` | Nullable |
| `severity` | `VARCHAR(15)` | `critical|high|medium|low|info` |
| `source_api` | `VARCHAR(40)` | `'osv' | 'deps_dev' | 'bandit' | 'semgrep_ce' | 'codeql' | 'secret_scanner'` |
| `reference_url` | `URL` | Nullable |
| Unique | | `(analysis_run_id, advisory_id, COALESCE(package_name,''), COALESCE(affected_version,''))` (via `UniqueConstraint` with `Coalesce`) |

---

### F. Custom Rules, Testing Intelligence, Notifications & Audit

#### `custom_rules` (`custom_rules.CustomRule`)
`id`, `organization_id` (FK), `name`, `slug`, `description`, `rule_type` (`regex|ast_pattern|forbidden_import`), `pattern`, `target_languages` (`JSONB`), `file_glob`, `severity`, `category`, `remediation_hint`, `is_enabled` (BOOLEAN), `created_by_id` (FK), `created_at`, `updated_at`.
Unique: `(organization_id, slug)`.

#### `custom_rule_executions` (`custom_rules.CustomRuleExecution`)
`id`, `custom_rule_id` (FK), `analysis_run_id` (FK), `files_scanned`, `matches_count`, `status` (`succeeded|failed|skipped`), `error_message`, `duration_ms`, `executed_at`.
Unique: `(custom_rule_id, analysis_run_id)`.

#### `test_runs` (`testing_intelligence.TestRun`)
Ingests real CI outputs only—**never fabricates test counts or coverage percentages**:
`id`, `repository_id` (FK), `pull_request_id` (Nullable FK), `commit_sha` (`CHAR(40)`), `report_format` (`junit_xml|pytest_json|jest_json`), `total_tests`, `passed_tests`, `failed_tests`, `skipped_tests`, `duration_seconds`, `failures_detail` (`JSONB`), `discovered_test_files` (`JSONB`), `uploaded_by_id` (Nullable FK), `ingested_at`.

#### `coverage_reports` & `coverage_files` (`testing_intelligence`)
- `coverage_reports`: `id`, `repository_id` (FK), `test_run_id` (Nullable FK), `commit_sha`, `report_format` (`cobertura_xml|lcov`), `line_rate` (nullable `DECIMAL(5,2)`), `branch_rate` (nullable), `lines_covered`, `lines_total`, `ingested_at`.
- `coverage_files`: `id`, `coverage_report_id` (FK), `file_path`, `line_rate`, `lines_covered`, `lines_total`, `uncovered_lines` (`JSONB`). Unique: `(coverage_report_id, file_path)`.

#### `notifications` (`notifications.Notification`)
`id`, `organization_id` (FK), `recipient_id` (FK → `users.id`), `event_type` (`finding.new|finding.assigned|analysis.completed|analysis.failed|pr.updated`), `title`, `body`, `entity_type`, `entity_id`, `action_url`, `is_read` (BOOLEAN default `false`), `read_at`, `created_at`.
Index: `(recipient_id, is_read, -created_at)`.

#### `audit_events` (`audit.AuditEvent`)
Append-only immutable audit log:
`id`, `organization_id` (Nullable FK), `actor_id` (Nullable FK → `users.id`), `actor_type` (`user|webhook|system`), `action` (e.g., `repo.connected`, `finding.suppressed`, `webhook.signature_failed`, `member.role_changed`), `target_type`, `target_id`, `metadata` (`JSONB` — secrets scrubbed), `ip_address`, `user_agent`, `created_at`.
Index: `(organization_id, -created_at)`, `(action, -created_at)`.

---

## 4. Revision-Aware Finding Fingerprinting & Deduplication

To prevent duplicate findings across re-runs, line shifts, and overlapping tools:

```python
canonical_input = "|".join([
    str(repository.id),
    normalized_file_path,          # POSIX slashes, repo-relative
    canonical_rule_group,          # e.g., cross-tool map or tool rule_id
    source_family,                 # "deterministic" vs "ai_suggestion"
    normalized_code_anchor,        # whitespace-collapsed line/symbol hash (NOT raw line number!)
])
fingerprint = hashlib.sha256(canonical_input.encode("utf-8")).hexdigest()
```

- **Why not include raw `start_line`?** If a developer inserts 3 lines above an existing issue, the finding keeps the same `fingerprint`, preserves its `assigned_to`/`suppressed` state, and simply records a new `FindingOccurrence` at the updated line for the new `commit_sha`.
- **Cross-tool merging**: If both `bandit` and `semgrep_ce` flag the same SQL injection line, both append to `Finding.sources` and record distinct `FindingOccurrence` rows linked to the same `Finding`.
- **AI separation**: Because `source_family` is part of the fingerprint, an AI suggestion **never** overwrites or merges into a verified deterministic scanner finding.

---

## 5. Multi-Tenant Organization Isolation & Integrity Rules

1. **Application layer**: Every DRF view inherits `OrgScopedMixin`, resolving the active org from URL or validated `X-Organization-ID` header and verifying `OrganizationMember` membership before any DB query executes.
2. **Database integrity**: `organization_id` is indexed and stored directly on `Repository`, `AnalysisRun`, `Finding`, `CustomRule`, `Notification`, and `AuditEvent`. Foreign key `on_delete` behaviors prevent orphan records.
3. **Duplicate prevention**: Unique constraints on `webhook_events.delivery_id`, `findings(repository_id, fingerprint)`, `finding_occurrences(finding_id, analysis_run_id, detected_by_tool)`, `quality_metrics(analysis_run_id, scope, file_path, metric_name, source_tool)`, and `tool_executions(analysis_run_id, tool_name)`.
4. **Transactions**: `AnalysisRun` finalization runs inside a single `transaction.atomic()` block using `bulk_create(..., update_conflicts=True)` / `update_or_create` so partial DB states never appear during concurrent reads.
