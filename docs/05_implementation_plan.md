# ReviewX — Implementation Roadmap (Phase 0 → Phase 7)

Each phase will be implemented, migrated, and tested before starting the next.

| Phase | Scope | Exit / Verification Gate |
| :--- | :--- | :--- |
| **Phase 0 (Current)** | Architecture, PostgreSQL schema/ER, REST API spec, Design System, Roadmap | User approves Phase 0 design |
| **Phase 1: Foundation** | Scaffold `reviewx/backend/` (Django 5 + DRF + PostgreSQL + 14 app skeletons + custom `User`, `Organization`, `OrganizationMember`, `OrganizationInvitation`, `AuditEvent`, `Notification` skeleton) and `reviewx/frontend/` (Vite JS/JSX, pure CSS3 design system tokens, shell, auth pages, org switcher, settings/members) | Migrations apply cleanly on PostgreSQL; register/login/logout/refresh/reset/RBAC/org-isolation pytest suite passes; frontend builds cleanly with zero TypeScript files |
| **Phase 2: GitHub & Repos** | Encrypted `GitHubConnection`, GitHub REST client (rate-limit aware), repo discovery/import, branch & language sync, webhook secret setup, `RepositoryPermission`, Repos list & detail UI, Integrations status UI | Mocked GitHub API tests pass; cross-org isolation verified; encrypted token never leaks in API JSON |
| **Phase 3: PR Ingestion & Orchestrator** | HMAC-verified webhook receiver (`X-Hub-Signature-256` + `X-GitHub-Delivery` idempotency), PR/commit/changed-file sync, `AnalysisRun`, PostgreSQL `AnalysisJob` queue (`SKIP LOCKED`), `run_analysis_worker` command, `ToolExecution`, GitHub Checks publisher, PR list & signature Code-Diff Workbench UI | Duplicate webhook delivery creates 0 duplicate jobs; invalid signature returns `401` and logs `AuditEvent`; worker claims, executes, heartbeats, handles retries, and renders real diffs |
| **Phase 4: Static, Security & SCA** | Isolated analyzer runners (`ruff`, `bandit`, `radon`, optional `eslint` w/ safe config, optional `semgrep_ce` w/ honest availability check), secret pattern scanner, Google OSV batch client + Google deps.dev client + DB advisory cache, CodeQL SARIF 2.1.0 ingestion, SonarQube Community Build optional adapter, revision-aware fingerprinting & deduplication, Findings Mgmt & Code Quality & Security UI | Zero untrusted code execution; duplicate runs produce 0 duplicate findings; line shifts preserve fingerprint; per-tool failures/unavailability surface accurately |
| **Phase 5: AI Code Review** | Backend-only `AIProviderClient` abstraction (`groq_client.py`, `gemini_client.py`), secret redaction, strict JSON schema validation, line/file verification against diff bounds, `AIReview` persistence, quota/429/timeout degradation, clear `AI Suggestion · Unverified` UI provenance | Mocked Groq/Gemini tests verify valid parsing, hallucinated line nulling, 429 graceful fallback, secret redaction, and AI-disabled mode leaving static analysis intact |
| **Phase 6: Analytics, Testing, Rules & Notifications** | Real SQL-backed analytics endpoints (Dashboard, trends, MTTR, hotspots), Testing Intelligence report ingestion (JUnit XML, pytest JSON, Cobertura, LCOV—zero fabrication), Custom Rules engine (ReDoS-safe regex + Python AST/forbidden import checks), Notifications stream & polling, remaining polished pages | Zero hardcoded/fake metrics; custom rule execution logged; empty states render cleanly before ingestion |
| **Phase 7: Verification & Deployment Prep** | Full pytest suite, frontend build & lint audit, security checklist review (secrets, CORS, CSRF, XSS, org isolation, webhook HMAC), PostgreSQL index/query audit (`EXPLAIN` / N+1 checks), OpenAPI schema export, production config & deployment runbook | All tests green, zero high/critical self-review issues, complete README & `.env.example` |

---

## Items for Your Approval Before Phase 1 Starts

1. **Project Directory**: Confirm creating the project at `C:\Users\navad\.gemini\antigravity\scratch\reviewx` (you can set it as your active workspace right after).
2. **PostgreSQL Version & Credentials**: PostgreSQL `16`, `17`, and `18` are installed locally—let me know which version/port you prefer (defaulting to `17` or whichever service is active, configured via `.env`).
3. **Frontend Bundler**: Confirm using **Vite** purely as a JavaScript/JSX dev server & static bundler (no TypeScript, no Next.js, no Node.js backend).
4. **AI Provider Default**: Defaulting `.env.example` to `AI_PROVIDER=groq` with `AI_ENABLED=false` (so static analysis runs out of the box and AI activates immediately once you supply `AI_API_KEY` and `AI_MODEL`, with Gemini also supported).
5. **Auth Mechanism**: Confirm **HttpOnly JWT cookies + CSRF token** (no tokens in `localStorage`).
