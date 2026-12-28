# ReviewX — System Architecture (Phase 0)

> [!IMPORTANT]
> This document defines the Phase 0 architecture for **ReviewX** (Automated Code Review & Quality Intelligence). Implementation of Phases 1–7 begins after architecture approval.

---

## 1. Strict Three-Layer Architecture

ReviewX consists of **exactly three primary application layers**. External APIs and local CLI analyzers are outbound integrations invoked by Django—never separate application layers, microservices, or mandatory infrastructure.

```mermaid
flowchart TB
    subgraph L1["Layer 1: Frontend (React 18, JS ES6+, HTML5, JSX, Pure CSS3)"]
        UI["Enterprise SPA (src/)"]
    end

    subgraph L2["Layer 2: Backend (Python 3.11+, Django 5.x, DRF)"]
        API["DRF REST API & Webhook Views"]
        SVC["Domain Services & Intelligence Engine"]
        EXEC["Django Worker Command (DB Queue Poller)"]
        INT["Integration Adapters (HTTP & Safe Local CLI)"]
        API --> SVC
        API -->|Enqueue AnalysisJob| DB
        EXEC -->|Claim job via SKIP LOCKED| DB
        EXEC --> SVC
        SVC --> INT
    end

    subgraph L3["Layer 3: Database (PostgreSQL 16/17/18)"]
        DB[("PostgreSQL Primary Store")]
    end

    subgraph EXT["External Integrations (Not Application Layers)"]
        GH["GitHub REST / Webhooks / Checks API"]
        OSV["Google OSV API & deps.dev API"]
        SQ["SonarQube Community Build (Optional)"]
        AI["AI Provider (Groq or Gemini)"]
        CLI["Local Analyzers (Ruff, Bandit, Radon, Semgrep CE, ESLint, CodeQL SARIF)"]
    end

    UI <-->|HTTPS JSON + HttpOnly Auth Cookie + CSRF| API
    API <--> DB
    EXEC <--> DB
    INT <--> GH
    INT <--> OSV
    INT <--> SQ
    INT <--> AI
    INT <--> CLI
```

### Explicit Exclusions (Enforced)
| Excluded | Why / ReviewX Alternative |
| :--- | :--- |
| TypeScript (`.ts`, `.tsx`) | Frontend uses pure JavaScript ES6+ and JSX only. |
| Next.js / Node.js backend / Express | Vite is used purely as a frontend dev/build bundler outputting static HTML/JS/CSS served separately or by static hosting. No Node.js backend runtime exists. |
| MongoDB | PostgreSQL handles relational entities plus structured `JSONB` payloads where flexible metadata is appropriate. |
| Redis / Celery / RabbitMQ | PostgreSQL-backed `AnalysisJob` table with `SELECT ... FOR UPDATE SKIP LOCKED` and a Django management command worker. |
| Django Channels / WebSockets | Efficient conditional HTTP polling (ETag / `updated_after` cursor) for live analysis run status and notifications. |

---

## 2. Environment Baseline (Inspected)

Detected on the local Windows workstation:
- **Python**: `3.11.0`
- **Node.js / npm**: `v22.18.0` / `10.9.3` (used strictly for React build tooling & optional isolated ESLint CLI invocation)
- **Git**: `2.50.1.windows.1`
- **PostgreSQL**: Versions `16`, `17`, and `18` installed under `C:\Program Files\PostgreSQL\` (`psql.exe` present; will be referenced directly or added to project env config)
- **Local Analyzers**: Not yet globally installed (`ruff`, `bandit`, `radon` will be installed inside the backend Python virtualenv in Phase 3; `semgrep` CE and `eslint` are optional adapter-detected tools with honest `unavailable` status reporting when absent)

---

## 3. Repository Structure

Proposed project root: `C:\Users\navad\.gemini\antigravity\scratch\reviewx` (recommended active workspace after approval).

```text
reviewx/
├── backend/
│   ├── manage.py
│   ├── pyproject.toml                  # Backend dependencies & ruff/pytest config
│   ├── .env.example                    # Documented env vars (never real secrets)
│   ├── config/
│   │   ├── settings/
│   │   │   ├── base.py
│   │   │   ├── development.py
│   │   │   └── production.py
│   │   ├── urls.py
│   │   ├── wsgi.py
│   │   └── exceptions.py               # Unified DRF error envelope
│   ├── apps/
│   │   ├── accounts/                   # Auth, profile, password reset
│   │   ├── organizations/              # Orgs, members, RBAC, invitations
│   │   ├── repositories/               # Connected repos, branches, languages, permissions
│   │   ├── integrations/               # GitHub REST/Webhooks/Checks, OSV, deps.dev, Sonar, AI
│   │   ├── pull_requests/              # PRs, commits, changed files, diffs
│   │   ├── analysis/                   # Orchestrator, AnalysisJob queue, AnalysisRun, worker
│   │   ├── code_quality/               # QualityMetric, complexity, duplication, maintainability
│   │   ├── security/                   # SecurityVulnerability, secret patterns, SCA
│   │   ├── testing_intelligence/       # CI test/coverage report ingestion (zero fabrication)
│   │   ├── findings/                   # Deduplicated Findings, Occurrences, lifecycle workflow
│   │   ├── analytics/                  # Aggregated trends, PR metrics, problematic files
│   │   ├── custom_rules/               # Org-defined pattern/AST rules & execution logs
│   │   ├── notifications/              # In-app notification stream & read state
│   │   └── audit/                      # Immutable security & state-change AuditEvent log
│   ├── analyzers/                      # Isolated local tool runners (Ruff, Bandit, Radon, ESLint, Semgrep)
│   └── tests/                          # Unit, API, integration, webhook & security tests
├── frontend/
│   ├── index.html
│   ├── package.json                    # React, React Router, Lucide icons, Vite (JS only)
│   ├── vite.config.js
│   └── src/
│       ├── assets/
│       ├── components/                 # Reusable UI primitives (Button, Badge, Table, DiffViewer...)
│       ├── pages/                      # Route-level pages matching the 12 modules
│       ├── features/                   # Domain-scoped UI modules (findings, prs, rules, analytics)
│       ├── services/                   # API client (fetch wrapper, CSRF, error normalization)
│       ├── hooks/                      # useAuth, useOrg, usePolling, useQueryParams
│       ├── utils/                      # Formatting, severity helpers, safe diff parsers
│       ├── styles/
│       │   ├── variables.css
│       │   ├── global.css
│       │   ├── typography.css
│       │   ├── layout.css
│       │   ├── components.css
│       │   └── responsive.css
│       ├── App.jsx
│       └── main.jsx
└── docs/                               # Copied Phase 0 specs & OpenAPI export
```

---

## 4. Non-Blocking Execution Model (Django + PostgreSQL)

Normal HTTP requests **never** block on static analyzers, GitHub bulk fetches, or AI calls.

### Mechanism: PostgreSQL Transactional Job Queue
1. Webhook handler or manual re-analyze endpoint validates input, records `WebhookEvent` / `AnalysisRun(status="queued")`, inserts an `AnalysisJob(status="pending")`, and returns `202 Accepted` in milliseconds.
2. **Primary worker**: `python manage.py run_analysis_worker` (a long-lived Django management command with configurable concurrency via `ThreadPoolExecutor`, default `max_workers=2`, bounded memory).
3. Jobs are claimed atomically inside a PostgreSQL transaction using:
   ```sql
   SELECT * FROM analysis_job
   WHERE status = 'pending' AND next_attempt_at <= NOW()
   ORDER BY priority DESC, created_at ASC
   FOR UPDATE SKIP LOCKED
   LIMIT 1;
   ```
4. **Heartbeats & Stale Recovery**: Active workers update `heartbeat_at` every 15s. On startup and periodically, jobs stuck in `running` past `ANALYSIS_STALE_TIMEOUT_SECONDS` (default 300s) are transitioned back to `pending` (if retries remain) or `failed` with explicit error detail.
5. **Retries & Backoff**: Transient network errors (GitHub 5xx, OSV timeout, AI 429) retry with exponential backoff up to `max_attempts = 3`. Permanent errors (invalid auth, unsupported language, syntax crash) fail cleanly and record `failure_reason` without silently discarding partial analyzer results.
6. **Cancellation & Idempotency**: A new push to the same PR head can mark superseded queued jobs as `cancelled` so stale commits don't waste quota.

> [!NOTE]
> For single-command local development convenience, `backend/scripts/dev` can optionally start the Django API and `run_analysis_worker` as separate processes in the same Python/Django layer—still zero Redis, zero Celery, zero extra frameworks.

---

## 5. ReviewX Intelligence Engine (17-Step Orchestration)

```mermaid
flowchart LR
    S1["1-3. Verify Webhook & Map PR"] --> S2["4-5. Fetch Diff, Files & Detect Languages"]
    S2 --> S3["6. Build Language-Aware Execution Plan"]
    S3 --> S4["7-10. Run Static, Security, SCA & Quality Tools"]
    S4 --> S5["11. Optional AI Review (Bounded Context)"]
    S5 --> S6["12-14. Normalize, Deduplicate & Score Risk"]
    S6 --> S7["15-17. Persist TX, Publish GH Check & Notify"]
```

### Detailed Pipeline Contract
1. **Receive GitHub webhook** (`POST /api/v1/integrations/github/webhooks/`) with raw request body preserved.
2. **Verify signature** (`X-Hub-Signature-256`) using HMAC-SHA256 and `hmac.compare_digest` against the repo/org webhook secret. Reject unverified deliveries with `401 Unauthorized` and log an `AuditEvent`. Deduplicate by `X-GitHub-Delivery` UUID.
3. **Identify repository & pull request** (`pull_request` opened/synchronize/reopened/closed-merged, `push`). Skip unsupported events with explicit `ignored` status.
4. **Retrieve commits & changed files** via GitHub REST API (paginated, ETag-aware, respecting rate-limit headers `X-RateLimit-Remaining` and `X-RateLimit-Reset`). Fetch file blobs strictly for changed/relevant files + lockfiles/manifests within size limits (`MAX_FILE_BYTES`, `MAX_FILES_PER_RUN`).
5. **Identify supported languages** from file extensions + GitHub languages metadata (e.g., Python, JavaScript/JSX, JSON/YAML/TOML configs, dependency manifests).
6. **Select appropriate tools** using a language-to-analyzer registry. *Never run every scanner against every language.*
   - Python (`.py`): `ruff`, `bandit`, `radon`, `semgrep_ce` (if available), custom AST/regex rules, SonarQube (if configured).
   - JavaScript/JSX (`.js`, `.jsx`, `.mjs`, `.cjs`): `eslint` (isolated ReviewX-managed config only), `semgrep_ce` (if available), custom rules.
   - Manifests/Lockfiles (`requirements*.txt`, `pyproject.toml`, `poetry.lock`, `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `go.mod`, `pom.xml`): `osv` + `deps_dev` + secret pattern detector.
   - All changed text diffs: secret detection + org custom regex rules.
7. **Run static analysis** in an ephemeral temp workspace (`tempfile.TemporaryDirectory`) with strict subprocess timeouts, stdout/stderr capture, and minimal environment variables.
8. **Run security analysis** (`bandit`, secret detection, `semgrep_ce` when installed, optional CodeQL SARIF ingestion).
9. **Check dependency vulnerabilities** by parsing manifest/lockfile coordinates in Python (never running `pip`/`npm`!) and querying **Google OSV** batch API + **Google deps.dev** metadata/license/advisory endpoints with response caching in PostgreSQL.
10. **Run quality analysis** (`radon` cyclomatic complexity & maintainability index, duplication heuristics / SonarQube Community Build metrics when configured).
11. **Run AI review (optional)** only when `AI_ENABLED=true` and `AI_API_KEY` is configured. Sends strictly scoped changed hunks, bounded surrounding context lines, and verified static/security findings (never whole repos, never secrets—secret-redacted before outbound call).
12. **Validate & normalize** every tool output and AI JSON response into a canonical `NormalizedFinding` dataclass. Reject malformed AI items; verify line numbers against actual file line count / diff ranges.
13. **Deduplicate** using deterministic revision-aware fingerprints (defined in `02_database_design.md`). Track multiple detections of the same issue as linked evidence/sources rather than duplicate rows.
14. **Calculate transparent risk indicators** using a documented, deterministic formula stored alongside its exact factor breakdown (`risk_breakdown` JSONB)—never opaque magic numbers:
    - Example weighted score per run (capped 0–100, exposed with exact counts): `critical*25 + high*10 + medium*4 + low*1` modified by verified-only vs unverified AI badge (AI unverified suggestions contribute `0` to confirmed security risk score and are displayed separately as advisory risk).
15. **Persist atomically** inside `transaction.atomic()` to PostgreSQL (`AnalysisRun`, `ToolExecution`, `Finding`, `FindingOccurrence`, `AIReview`, `QualityMetric`, `SecurityVulnerability`, `CustomRuleExecution`).
16. **Publish GitHub Check Run** via Checks API (when GitHub token/app has `checks:write` permission) with status, summary, conclusion (`success`, `neutral`, `action_required`, `failure`), and line-specific annotations (batched in chunks of 50 per GitHub API limit). Record check publication failures without failing the stored analysis.
17. **Display in ReviewX & emit notifications** (`analysis.completed`, `analysis.failed`, `finding.critical_created`, `pr.updated`) and write `AuditEvent`.

---

## 6. External Integrations Matrix & Honest Licensing Notes

| Integration | Purpose | Auth / Config | Licensing & Operational Constraints | Degradation When Absent/Blocked |
| :--- | :--- | :--- | :--- | :--- |
| **GitHub REST API** | Repos, branches, blobs, PRs, commits, reviews | OAuth/PAT or GitHub App Installation token (encrypted at rest via Fernet) | Respect REST rate limits (5,000 req/hr auth); secondary rate limit backoff | Explicit `rate_limited` / `auth_failed` state shown in UI |
| **GitHub Webhooks** | Event-driven PR & push triggers | Per-connection HMAC secret (`X-Hub-Signature-256`) | Mandatory signature verification; reject invalid/missing signatures | Manual sync/re-analyze still available via authenticated API |
| **GitHub Checks API** | Check runs & inline PR annotations | Requires `checks:write` permission | Max 50 annotations per PATCH request; line annotations require valid diff/file lines | Stored findings stay visible in ReviewX; check status logged as `skipped`/`failed` |
| **SonarQube Community Build** | Code smells, bugs, duplication, maintainability | `SONARQUBE_URL`, `SONARQUBE_TOKEN` | Free Community Build analyzes default branch only (no built-in PR decoration—ReviewX supplies PR analysis directly) | Marked `not_configured`; local `radon`/`ruff`/`eslint` continue normally |
| **Semgrep Community Edition** | Static & security pattern rules | Local CLI `semgrep` | LGPL-2.1 CE engine; respect Semgrep rule registry license restrictions (do not bundle proprietary Pro rules); native Windows execution is limited—WSL/Linux recommended | Marked `unavailable` in `ToolExecution` log; `bandit`/`ruff`/custom rules continue |
| **CodeQL** | Semantic & data-flow security analysis | SARIF ingestion endpoint &/or GitHub Code Scanning API | GitHub Code Security is free for public OSS repos; private commercial repos require a GitHub Code Security license | Only queried/ingested when eligible; never runs unauthorized CodeQL bundles |
| **Google OSV API** | Dependency vulnerability lookup (`/v1/querybatch`) | Public HTTPS API (no key required) | Rate-respecting batch queries; cache responses in DB by `(ecosystem, name, version)` | Partial failure recorded in `ToolExecution`; cached advisories reused with timestamp |
| **Google deps.dev API** | Package metadata, licenses, supply-chain links | Public HTTPS API | Read-only enrichment for packages discovered in manifests | Missing metadata left `null` (never fabricated) |
| **Local Tools** (`ruff`, `bandit`, `radon`, `eslint`) | Fast Python & JS static/security/complexity checks | Invoked by Django via `subprocess.run(..., shell=False)` | Executed on static files only; ESLint uses ReviewX-controlled config (`--no-config-lookup` / isolated flat config) with zero repo plugins | Per-tool status recorded (`succeeded`, `failed`, `unavailable`, `skipped`) |

---

## 7. AI-Powered Code Review Architecture

### Backend Configuration (Never in Frontend)
```env
AI_ENABLED=false
AI_PROVIDER=groq          # "groq" | "gemini"
AI_API_KEY=               # Never committed, never exposed via API or React
AI_MODEL=                 # Explicit provider-supported free-tier model name
AI_TIMEOUT_SECONDS=30
AI_MAX_INPUT_CHARS=24000
AI_MAX_FILES_PER_REVIEW=10
```

### Provider Adapter Pattern (`apps/integrations/ai/`)
- `base.py`: `AIProviderClient` abstract interface (`review_diff(context) -> AIProviderResponse`), shared error hierarchy (`AIRateLimitError`, `AIQuotaExceededError`, `AITimeoutError`, `AIProviderError`).
- `groq_client.py`: Calls Groq's OpenAI-compatible Chat Completions endpoint with `response_format={"type": "json_object"}`, Bearer auth, `Retry-After` handling.
- `gemini_client.py`: Calls Google Gemini's `generateContent` endpoint with provider-specific request schema, `x-goog-api-key` header, `generationConfig.responseMimeType = "application/json"`, and safety/finishReason checks.
- **No assumption of wire compatibility** between providers.

### Anti-Hallucination & Trust Boundary Rules
1. **Secret Redaction**: Before sending any code chunk externally, strip matching secret patterns (API keys, private keys, JWTs, bearer tokens) and replace with `[REDACTED]`.
2. **Strict Schema Validation**: Validate parsed JSON with a strict Pydantic/DRF serializer requiring:
   - `title`, `description`, `file_path`, `start_line` (nullable), `end_line` (nullable), `severity` (`critical|high|medium|low|info`), `confidence` (`0.0–1.0`), `evidence`, `remediation`, `category`.
3. **Line & File Verification**: Verify `file_path` is in the PR's changed file set. Verify `start_line`/`end_line` lie within actual retrieved file bounds (and flag whether they lie inside a diff hunk). Out-of-bounds line numbers are **nulled out** and `location_verified=false` is recorded—never invented.
4. **Provenance Labeling**: AI findings always store `source_type="ai_suggestion"`, `is_verified=false`, and `requires_human_review=true`. UI visually separates:
   - `Static Analyzer` (e.g., Ruff, ESLint, Radon, SonarQube)
   - `Security Scanner` (e.g., Bandit, Semgrep CE, CodeQL, OSV, Secret Detector)
   - `AI Suggestion` (advisory, never auto-labeled as confirmed vulnerability)
5. **Quota & Failure Isolation**: HTTP 429 / quota exhaustion / timeout records `AIReview(status="rate_limited" | "quota_exceeded" | "timeout" | "failed")`, preserves all static/security results, and never fails the entire `AnalysisRun`.

---

## 8. Security & Untrusted Code Isolation

- **Zero execution of untrusted repository code** on the main Django server: no `git` hooks, no `pip install`, no `npm install`, no `pytest`, no `python setup.py`, no dynamic imports, no ESLint plugins from target repos.
- **Subprocess hardening**: `shell=False`, explicit binary path allowlist, strict timeouts, minimal env (no Django secrets/AI keys passed to analyzer subprocesses), temp directories wiped in `finally`.
- **Encryption at rest**: GitHub tokens and webhook secrets encrypted using Fernet (`FIELD_ENCRYPTION_KEY` from backend env) with masked display in API responses (`ghp_••••1234`).
- **Organization isolation**: Every tenant-scoped queryset filters explicitly through a base `OrgScopedViewSet` / service guard validating membership and role permissions (`404` or `403` on cross-org resource access).
- **Safe diff rendering**: React renders code as text nodes only (never `dangerouslySetInnerHTML`) to prevent XSS from malicious PR content.
- **Testing intelligence safety**: ReviewX discovers test files statically via filename/AST patterns and **ingests** CI-produced JUnit XML / pytest JSON / LCOV / Cobertura reports over authenticated endpoints—never executing repo test suites on the server and never inventing coverage numbers.
