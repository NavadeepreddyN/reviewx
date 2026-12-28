# ReviewX — Design System & UI Architecture (Phase 0)

ReviewX adopts a **white-first, high-trust enterprise engineering aesthetic**—calm, crisp, dense without clutter, and unmistakably distinct. Think precision engineering instrumentation, not decorative SaaS marketing.

---

## 1. Visual Design Tokens (`src/styles/variables.css`)

### Color Palette (Exact Specification)
| Token | Hex | Usage |
| :--- | :--- | :--- |
| `--rx-navy` | `#172554` | Brand mark, primary CTA buttons, active sidebar indicator |
| `--rx-navy-hover` | `#1E293B` | Hover state for primary buttons, code header chrome |
| `--rx-indigo` | `#4F46E5` | Interactive links, focus rings, AI Suggestion accent (subtle border/text, never neon) |
| `--rx-teal` | `#0F766E` | Quality & maintainability series, secondary positive accent |
| `--rx-bg` | `#F8FAFC` | Main app canvas |
| `--rx-surface` | `#FFFFFF` | Cards, panels, tables, drawers, topbar |
| `--rx-surface-muted` | `#F1F5F9` | Table headers, code gutters, subtle hover/active rows |
| `--rx-border` | `#E2E8F0` | Hairline 1px borders across all surfaces |
| `--rx-border-strong` | `#CBD5E1` | Input hover, active divider |
| `--rx-text` | `#0F172A` | Headings, primary values, strong labels |
| `--rx-text-secondary` | `#475569` | Body copy, table cells, descriptions |
| `--rx-text-muted` | `#64748B` | Captions, metadata, timestamps, empty hints |

### Semantic Severity & Status Colors
Tinted pills use ultra-subtle neutral/pastel backgrounds (`6–8%` opacity) with crisp `1px` borders and strong AA+ text contrast:

| Severity / Status | Foreground | Background | Border |
| :--- | :--- | :--- | :--- |
| Critical | `#B91C1C` | `#FEF2F2` | `#FECACA` |
| High | `#C2410C` | `#FFF7ED` | `#FED7AA` |
| Medium | `#B45309` | `#FFFBEB` | `#FDE68A` |
| Low | `#2563EB` | `#EFF6FF` | `#BFDBFE` |
| Success / Passed | `#15803D` | `#F0FDF4` | `#BBF7D0` |
| Neutral / Unverified | `#475569` | `#F1F5F9` | `#CBD5E1` |

### Strict Anti-Patterns (Never Used)
- No neon colors, glowing shadows, gradients on cards/buttons, or rainbow charts.
- No glassmorphism, backdrop blurs over busy content, or floating gimmick blobs.
- No cartoon illustrations, emoji icons, or decorative animation loops.
- No duplicate KPI cards showing the same count twice on one view.
- No fake sparklines or placeholder metrics—when data doesn't exist, show a crisp, informative **Empty State** explaining how to connect/trigger/upload real data.

---

## 2. Typography (`src/styles/typography.css`)

- **UI Font**: `Inter` (`400`, `500`, `600`, `700`), fallback `system-ui, -apple-system, sans-serif`.
- **Code / SHA / Metrics Font**: `JetBrains Mono` (`400`, `500`, `600`), with `font-variant-numeric: tabular-nums` on all numeric KPIs, table counts, line numbers, and timestamps.

| Role | Size / Line Height | Weight | Tracking |
| :--- | :--- | :--- | :--- |
| Page Title (`h1`) | `22px / 28px` | `600` | `-0.02em` |
| Section Heading (`h2`) | `16px / 24px` | `600` | `-0.015em` |
| Card Title (`h3`) | `14px / 20px` | `600` | `-0.01em` |
| Body / Table Cell | `13.5px / 20px` | `400` | `0` |
| Small / Meta | `12px / 16px` | `500` | `0.01em` |
| Micro Badge | `11px / 14px` | `600` | `0.02em` |
| Code Diff | `12.5px / 19px` | `400` (`JetBrains Mono`) | `0` |

---

## 3. Spacing, Radii & Elevation

- **Spacing Scale**: `4px` base (`4, 8, 12, 16, 20, 24, 32, 40, 48px`).
- **Radii**: `6px` controls/inputs/badges, `8px` cards/panels/drawers, `10px` modals.
- **Elevation**: Border-first hierarchy (`1px solid #E2E8F0`). Subtle shadow reserved *only* for floating menus, modals, and slide-over drawers (`0 4px 16px rgba(15, 23, 42, 0.08)`).

---

## 4. Application Shell Layout (`src/styles/layout.css`)

- **Fixed Left Sidebar** (`240px`, collapsible on tablet/mobile):
  - ReviewX geometric wordmark (crisp monochrome SVG mark in `#172554`) + Org Switcher dropdown.
  - Grouped nav sections (minimal, scannable, Lucide stroke icons `1.75px`):
    - **Overview**: Dashboard
    - **Code Review**: Repositories, Pull Requests, Findings
    - **Intelligence**: Code Quality, Security, Testing, Analytics
    - **Configure**: Custom Rules, Integrations, Settings (Org, Members, Audit)
- **Top Utility Bar** (`56px`, `#FFFFFF`, bottom hairline border):
  - Breadcrumb context (Org / Repo / PR).
  - Global `Ctrl+K` quick-jump / search trigger.
  - Active analysis indicator (only visible when runs are `queued`/`running`).
  - Notifications bell with unread count dot + User avatar menu.
- **Main Content Canvas** (`#F8FAFC`):
  - Max reading width `1400px` centered with `24px` horizontal padding (code-diff view expands to full width for maximum horizontal diff comfort).

---

## 5. Finding Provenance Visual Distinction

Every finding badge and inline diff card clearly identifies **who** produced it so engineers never confuse AI suggestions with deterministic scanners:

| Source Type | Badge Label | Visual Treatment |
| :--- | :--- | :--- |
| `static_analyzer` | `Static` (e.g., Ruff, ESLint, Radon) | Neutral slate border, tool tag in mono |
| `security_scanner` | `Security` (e.g., Bandit, Semgrep, OSV, CodeQL) | Crisp shield icon + severity border |
| `ai_suggestion` | `AI Suggestion · Unverified` | Subtle indigo left accent (`3px solid #4F46E5`), sparkle-free crisp tag, explicit `"Advisory — verify before acting"` line |
| `custom_rule` | `Custom Rule` | Muted teal tag (`#0F766E`) + org rule slug |

---

## 6. Signature Screen: Pull Request Code-Diff Workbench

- **Sticky PR Header**: PR number, title, state badge, `base ← head` mono branch chips, commit selector dropdown, analysis run status, risk score with clickable formula popover, and `Re-analyze` button.
- **Two-Pane Split**:
  - **Left File Tree** (`260px`, collapsible): Changed files grouped by directory, status letter (`A`/`M`/`D`/`R`), `+add / -del`, inline finding count badge.
  - **Right Diff Surface**: Monospace unified/split toggle, syntax-neutral accessible tint (`#F0FDF4` added lines, `#FEF2F2` removed lines), crisp line gutters, and **expandable inline finding annotations** anchored strictly beneath verified lines. Findings with `location_verified=false` appear in a dedicated **"File-level / Unanchored Suggestions"** tray above the diff—never faked onto random lines.
- **Right Slide-Over Drawer (on click)**: Full evidence, remediation snippet, CWE/OSV link, occurrence history across commits, assignment, resolve, or suppress-with-reason form.

---

## 7. Reusable Component Inventory (`src/components/`)

- **Layout**: `AppShell`, `Sidebar`, `Topbar`, `PageHeader`, `OrgSwitcher`, `EmptyState`, `ErrorBanner`, `StatusStrip`
- **Primitives**: `Button`, `IconButton`, `Input`, `Select`, `Textarea`, `Checkbox`, `Switch`, `Tabs`, `Tooltip`, `DropdownMenu`, `Modal`, `Drawer`
- **Data Display**: `DataTable` (sortable, sticky header, server pagination, skeleton loading), `StatCard` (single authoritative metric + real delta only), `SeverityBadge`, `ProvenanceBadge`, `RunStatusBadge`, `CodeBlock`, `DiffViewer`, `LineChart` / `BarChart` (restrained SVG/Recharts palette: `#172554`, `#0F766E`, `#4F46E5`, `#B91C1C`, `#CBD5E1`)
- **Feedback**: `Toast`, `ConfirmDialog`, `Pagination`, `Skeleton`, `FilterBar`

---

## 8. Route / Page Map (All 12 Modules)

| Route | Module | Key Purpose |
| :--- | :--- | :--- |
| `/login`, `/register`, `/forgot-password`, `/reset-password` | Auth | Clean split or centered white card auth flow |
| `/o/:orgSlug/dashboard` | Dashboard | Connected repos, analyzed PRs, open & critical findings, real trends, recent runs, repo health |
| `/o/:orgSlug/repositories` | Repositories | Import GitHub repos, language bars, health status |
| `/o/:orgSlug/repositories/:repoId` | Repo Detail | Branches, config (AI opt-in, auto-analyze), analysis history |
| `/o/:orgSlug/pull-requests` | PR Intelligence | Cross-repo PR review queue |
| `/o/:orgSlug/repositories/:repoId/pulls/:prNumber` | PR Diff Workbench | Signature code-diff + inline findings + AI review summary |
| `/o/:orgSlug/findings` | Findings Mgmt | Search, multi-facet filter, assign, resolve, suppress, reopen |
| `/o/:orgSlug/quality` | Code Quality | Complexity, maintainability, smells, duplication, file rankings |
| `/o/:orgSlug/security` | Security Intel | Vulnerabilities, dependency SCA table (OSV + deps.dev), SARIF upload |
| `/o/:orgSlug/testing` | Testing Intel | CI report ingestion, test history, coverage breakdown (honest `No Data` state) |
| `/o/:orgSlug/analytics` | Engineering Analytics | Trends, PR throughput, MTTR, problematic files |
| `/o/:orgSlug/rules` | Custom Rules | Rule builder, enable/disable, severity, execution log |
| `/o/:orgSlug/integrations` | Integrations | GitHub connections, webhook delivery log, tool/AI availability status |
| `/o/:orgSlug/notifications` | Notifications | Full alert feed with mark-read controls |
| `/o/:orgSlug/settings` | Org & Audit | Profile, org settings, member roles, invitations, immutable audit log |
