# ReviewX — Enterprise Automated Code Review & Quality Intelligence Platform

ReviewX is a production-oriented automated code review, code quality intelligence, security analysis, dependency vulnerability detection, and AI-assisted code review platform built strictly with a straightforward three-layer stack:

1. **Frontend**: React 18, JavaScript ES6+, HTML5, JSX, Pure CSS3 (zero TypeScript, Next.js, Tailwind, or Bootstrap)
2. **Backend**: Python 3.11+, Django 5.2, Django REST Framework
3. **Database**: PostgreSQL (16 / 17 / 18)

External outbound integrations invoked exclusively by Django:
- **GitHub REST API**, **GitHub Webhooks** (HMAC-SHA256 verified & idempotent), and **GitHub Checks API**
- **Google OSV API** (dependency vulnerability scanning with PostgreSQL advisory caching)
- **Configurable AI Provider Adapter** (`groq` or `gemini`, backend-only API keys)
- **Static Analysis Tools**: Ruff, Bandit, Radon, ESLint (isolated `--no-config-lookup`), Semgrep CE, and optional SonarQube Community Build REST adapter

> **Explicit Exclusions Enforced**: Zero Docker / Docker Compose, Kubernetes, Redis, Celery, Django Channels, Microservices, MongoDB, Node.js backend, Express.js, Next.js, TypeScript, Tailwind CSS, or Bootstrap.

---

## Core Modules Implemented

- **Authentication & User Management** (`apps/accounts`): Email-based custom `User`, Argon2/PBKDF2 hashing, HttpOnly cookie JWT + CSRF double-submit protection (zero tokens in `localStorage`), password reset (SHA-256 single-use token hashes, non-enumerating), profile & password update.
- **Organizations & RBAC** (`apps/organizations`): Multi-tenant isolation with 5 roles (`owner`, `admin`, `developer`, `reviewer`, `readonly`), invitations, and strict server-side `get_org_context()` enforcement across every org-scoped endpoint.
- **GitHub Integration & Repositories** (`apps/integrations`, `apps/repositories`): Fernet-encrypted token & webhook secret storage (masked hints only in API JSON), rate-limit-aware GitHub REST v3 client, repository import/sync/branches/settings, per-repo permission overrides, HMAC-SHA256 idempotent webhook receiver (`X-GitHub-Delivery`).
- **Pull Request Management** (`apps/pull_requests`): PR listing, filters, metadata, commit history, two-pane changed-files & safe diff patch viewer, manual sync, and analysis triggering.
- **Automated Code Analysis Engine** (`apps/analysis`, `analyzers/`): Non-blocking PostgreSQL job queue (`AnalysisJob` with `SELECT ... FOR UPDATE SKIP LOCKED`), Django worker (`run_analysis_worker`), language-aware analyzer selection, secret detection & redaction, honest run statuses (`pending`, `running`, `completed`, `failed`, `partially_completed`, `cancelled`), GitHub Checks API publishing (≤50 annotations per call).
- **Code Quality Intelligence** (`apps/code_quality`): Cyclomatic complexity, maintainability index, duplication & technical debt indicators (when SonarQube is configured), file complexity hotspots.
- **Security Intelligence** (`apps/security`): Static security findings, secret-pattern alerts, static manifest parsers (`requirements*.txt`, `package-lock.json`, `package.json`), Google OSV API batch scanning & caching.
- **AI-Assisted Code Review** (`apps/integrations/ai/`): Provider adapter for Groq or Gemini, secret redaction before egress, strict JSON schema validation, file-path & line-bounds verification (hallucinated lines nulled, never invented), advisory-only provenance (`is_verified=False`, contributes `0` to confirmed risk score).
- **Findings Management** (`apps/findings`): Revision-aware deterministic fingerprinting, occurrence history across commits, lifecycle statuses (`open`, `in_progress`, `resolved`, `ignored` with mandatory reason), filtering, search, and assignment.
- **Engineering Analytics & Dashboard** (`apps/analytics`): Real SQL-aggregated KPIs, quality/security/resolution trends (restrained SVG charts), repository comparisons, and honest empty states for new organizations.
- **Custom Rules** (`apps/custom_rules`): Organization-level regex, Python AST `forbidden_import`, and quality threshold rules evaluated automatically during analysis.
- **Notifications & Audit Trail** (`apps/notifications`, `apps/audit`): Analysis completion/failure, critical finding, high-severity vulnerability, and PR notifications with read/unread state; immutable `AuditEvent` log with automatic secret scrubbing.

---

## Local Setup

### 1. PostgreSQL
Start your local PostgreSQL server (v16, v17, or v18) and create a database named `reviewx`.

### 2. Backend (Django DRF)
```powershell
cd backend
copy .env.example .env
# Populate POSTGRES_PASSWORD, POSTGRES_PORT, DJANGO_SECRET_KEY, and FIELD_ENCRYPTION_KEY
# Generate FIELD_ENCRYPTION_KEY with:
#   .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver 8000
```

### 3. Analysis Worker (Non-Blocking Without Redis/Celery)
In a second terminal:
```powershell
cd backend
.\.venv\Scripts\python.exe manage.py run_analysis_worker
```
Use `--once` to process a single pending job and exit.

**Optional static analysis CLI tools** (install inside `backend/.venv`):
```powershell
.\.venv\Scripts\pip.exe install ruff bandit radon
```
`semgrep` and `eslint` are detected automatically when installed on `PATH`. Any absent CLI honestly records `unavailable` in `ToolExecution` (never silently ignored).

**Optional AI provider** (backend `.env` only — never in frontend):
```env
AI_ENABLED=true
AI_PROVIDER=groq          # or gemini
AI_API_KEY=your_api_key
AI_MODEL=your_supported_model
```

### 4. Frontend (React + JS + Pure CSS3)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

---

## Documented Limitations of the Django/PostgreSQL Job Queue
1. **Separate worker process required**: Pending jobs remain in `Pending` until `python manage.py run_analysis_worker` is running.
2. **Polling latency & DB load**: Workers poll PostgreSQL at a short interval (default 2s) rather than receiving push messages from a broker. Well-suited for small-to-medium teams, not high-throughput multi-thousand job/sec bursts.
3. **Single-host concurrency**: Analyzer subprocesses share CPU/memory with the host unless bounded via `ANALYSIS_WORKER_CONCURRENCY`.
4. **No distributed DAG fan-out**: Pipeline steps run sequentially per analysis run inside the orchestrator.

---

## Testing & Verification
```powershell
cd backend
# Pure unit tests (no DB or network required — 43 tests):
.\.venv\Scripts\pytest.exe tests\test_phase2_github_unit.py tests\test_phase3_analysis_unit.py tests\test_phase4_ai_unit.py tests\test_phase5_rules_unit.py -v

# Full suite including PostgreSQL integration tests (requires running PostgreSQL + backend\.env):
.\.venv\Scripts\pytest.exe -v

# Frontend production build:
cd ..\frontend
npm run build
```

API documentation when Django is running:
- Swagger UI: `http://127.0.0.1:8000/api/docs/`
- OpenAPI Schema: `http://127.0.0.1:8000/api/schema/`

## Architecture & Design Docs
- [Architecture](docs/01_architecture.md)
- [Database Design & ER Diagram](docs/02_database_design.md)
- [REST API Specification](docs/03_api_specification.md)
- [Design System](docs/04_design_system.md)
- [Implementation Plan](docs/05_implementation_plan.md)
