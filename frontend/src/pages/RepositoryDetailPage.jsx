import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, ExternalLink, GitBranch, GitPullRequest, Play, RefreshCw, ShieldCheck, Trash2 } from "lucide-react";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { EmptyState } from "../components/EmptyState";
import { useToast } from "../context/ToastContext";
import { useAuth } from "../hooks/useAuth";
import { AppShell } from "../layouts/AppShell";
import { api } from "../services/api";

const LANG_COLORS = ["#A67C00", "#181612", "#0F766E", "#736B5E", "#D4A017", "#5C564C"];

export function RepositoryDetailPage() {
  const { orgSlug, repoId } = useParams();
  const navigate = useNavigate();
  const { organizations } = useAuth();
  const toast = useToast();
  const activeOrg = organizations.find((o) => o.slug === orgSlug);
  const isAdmin = ["owner", "admin"].includes(activeOrg?.my_role);
  const canSync = ["owner", "admin", "developer", "reviewer"].includes(activeOrg?.my_role);

  const [tab, setTab] = useState("overview");
  const [repo, setRepo] = useState(null);
  const [branches, setBranches] = useState([]);
  const [prs, setPrs] = useState([]);
  const [perms, setPerms] = useState([]);
  const [members, setMembers] = useState([]);
  const [runs, setRuns] = useState([]);
  const [analyzing, setAnalyzing] = useState(false);
  const [autoAnalyze, setAutoAnalyze] = useState(true);
  const [aiEnabled, setAiEnabled] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [selectedUserId, setSelectedUserId] = useState("");
  const [selectedAccess, setSelectedAccess] = useState("write");
  const [error, setError] = useState("");

  const loadRuns = useCallback(async () => {
    try {
      const res = await api.get(`/orgs/${orgSlug}/analysis-runs/?repo_id=${repoId}`);
      setRuns(res.results || []);
    } catch {
      /* ignore soft refresh errors */
    }
  }, [orgSlug, repoId]);

  const loadRepo = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [repoData, branchRes, prRes, runRes] = await Promise.all([
        api.get(`/orgs/${orgSlug}/repos/${repoId}/`),
        api.get(`/orgs/${orgSlug}/repos/${repoId}/branches/`),
        api.get(`/orgs/${orgSlug}/pull-requests/?repo_id=${repoId}`),
        api.get(`/orgs/${orgSlug}/analysis-runs/?repo_id=${repoId}`),
      ]);
      setRepo(repoData);
      setAutoAnalyze(Boolean(repoData.auto_analyze_prs));
      setAiEnabled(Boolean(repoData.ai_review_enabled));
      setBranches(branchRes.results || []);
      setPrs(prRes.results || []);
      setRuns(runRes.results || []);

      if (isAdmin) {
        const [permRes, memberRes] = await Promise.all([
          api.get(`/orgs/${orgSlug}/repos/${repoId}/permissions/`),
          api.get(`/orgs/${orgSlug}/members/`),
        ]);
        setPerms(permRes.results || []);
        setMembers(memberRes.results || []);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgSlug, repoId, isAdmin]);

  useEffect(() => {
    loadRepo();
  }, [loadRepo]);

  useEffect(() => {
    const active = runs.some((r) => r.status === "pending" || r.status === "running");
    if (!active) return undefined;
    const t = window.setInterval(loadRuns, 3000);
    return () => window.clearInterval(t);
  }, [runs, loadRuns]);

  const handleAnalyzeRepo = async () => {
    setAnalyzing(true);
    try {
      await api.post(`/orgs/${orgSlug}/repos/${repoId}/analyze/`);
      toast.push("Repository analysis started! Results will appear automatically in a few seconds.", "success", 4000);
      setTab("analysis");
      await loadRuns();
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSync = async () => {
    setSyncing(true);
    try {
      await api.post(`/orgs/${orgSlug}/repos/${repoId}/sync/`);
      toast.push("Repository synchronized with GitHub.", "success");
      await loadRepo();
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setSyncing(false);
    }
  };

  const handleSaveSettings = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const updated = await api.patch(`/orgs/${orgSlug}/repos/${repoId}/`, {
        auto_analyze_prs: autoAnalyze,
        ai_review_enabled: aiEnabled,
      });
      setRepo(updated);
      toast.push("Repository settings saved.", "success");
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    setDeleting(true);
    try {
      await api.delete(`/orgs/${orgSlug}/repos/${repoId}/`);
      toast.push("Repository disconnected.", "success");
      navigate(`/o/${orgSlug}/repositories`);
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setDeleting(false);
    }
  };

  const handleUpsertPerm = async (e) => {
    e.preventDefault();
    if (!selectedUserId) return;
    try {
      await api.put(`/orgs/${orgSlug}/repos/${repoId}/permissions/${selectedUserId}/`, {
        access_level: selectedAccess,
      });
      toast.push("Repository permission saved.", "success");
      setSelectedUserId("");
      await loadRepo();
    } catch (err) {
      toast.push(err.message, "error");
    }
  };

  const handleRemovePerm = async (userId) => {
    try {
      await api.delete(`/orgs/${orgSlug}/repos/${repoId}/permissions/${userId}/`);
      toast.push("Permission override removed.", "success");
      await loadRepo();
    } catch (err) {
      toast.push(err.message, "error");
    }
  };

  const langEntries = Object.entries(repo?.languages || {}).sort((a, b) => b[1] - a[1]);
  const totalBytes = langEntries.reduce((sum, [, v]) => sum + Number(v || 0), 0);

  return (
    <AppShell title={repo?.full_name || "Repository"}>
      <div style={{ marginBottom: 14 }}>
        <Link to={`/o/${orgSlug}/repositories`} className="rx-row" style={{ width: "fit-content", fontSize: 13 }}>
          <ArrowLeft size={14} />
          Back to Repositories
        </Link>
      </div>

      {error && <div className="rx-alert rx-alert-error">{error}</div>}

      {loading || !repo ? (
        <section className="rx-card rx-card-body"><span className="rx-skeleton" style={{ height: 140 }} /></section>
      ) : (
        <>
          <div className="rx-page-header">
            <div>
              <div className="rx-row" style={{ gap: 10 }}>
                <h1 className="rx-h1 rx-mono" style={{ fontSize: 21 }}>{repo.full_name}</h1>
                <Badge>{repo.visibility}</Badge>
                <Badge variant={repo.webhook_configured ? "success" : "default"}>
                  {repo.webhook_configured ? "Webhook Active" : "Manual Sync"}
                </Badge>
              </div>
              {repo.description && <p className="rx-subtitle">{repo.description}</p>}
            </div>
            <div className="rx-row">
              {repo.html_url && (
                <a href={repo.html_url} target="_blank" rel="noreferrer" className="rx-btn rx-btn-secondary rx-btn-sm">
                  <ExternalLink size={14} />
                  GitHub
                </a>
              )}
              {canSync && (
                <>
                  <Button variant="secondary" size="sm" onClick={handleSync} disabled={syncing}>
                    <RefreshCw size={14} />
                    {syncing ? "Syncing..." : "Sync Now"}
                  </Button>
                  <Button size="sm" onClick={handleAnalyzeRepo} disabled={analyzing}>
                    <Play size={14} />
                    {analyzing ? "Queueing..." : "Analyze Repository"}
                  </Button>
                </>
              )}
              {isAdmin && (
                <Button variant="danger" size="sm" onClick={() => setConfirmDelete(true)}>
                  <Trash2 size={14} />
                </Button>
              )}
            </div>
          </div>

          <div className="rx-tabs" role="tablist">
            <button type="button" className={`rx-tab ${tab === "overview" ? "is-active" : ""}`} onClick={() => setTab("overview")}>
              Overview &amp; Settings
            </button>
            <button type="button" className={`rx-tab ${tab === "prs" ? "is-active" : ""}`} onClick={() => setTab("prs")}>
              Pull Requests ({repo.pull_request_count})
            </button>
            <button type="button" className={`rx-tab ${tab === "analysis" ? "is-active" : ""}`} onClick={() => setTab("analysis")}>
              Analysis History ({runs.length})
            </button>
            {isAdmin && (
              <button type="button" className={`rx-tab ${tab === "permissions" ? "is-active" : ""}`} onClick={() => setTab("permissions")}>
                Permissions
              </button>
            )}
          </div>

          {tab === "overview" && (
            <div className="rx-grid-2">
              <section className="rx-card">
                <div className="rx-card-header">
                  <h2 className="rx-h3">Languages &amp; Branches</h2>
                </div>
                <div className="rx-card-body">
                  {langEntries.length > 0 ? (
                    <div style={{ marginBottom: 20 }}>
                      <div className="rx-lang-bar" style={{ marginBottom: 8 }}>
                        {langEntries.map(([lang, bytes], idx) => (
                          <div
                            key={lang}
                            title={`${lang}: ${((bytes / totalBytes) * 100).toFixed(1)}%`}
                            style={{
                              width: `${(bytes / totalBytes) * 100}%`,
                              backgroundColor: LANG_COLORS[idx % LANG_COLORS.length],
                            }}
                          />
                        ))}
                      </div>
                      <div className="rx-row" style={{ flexWrap: "wrap", gap: 10 }}>
                        {langEntries.slice(0, 6).map(([lang, bytes], idx) => (
                          <span key={lang} className="rx-muted" style={{ fontSize: 12, display: "inline-flex", alignItems: "center", gap: 5 }}>
                            <span
                              style={{
                                width: 8,
                                height: 8,
                                borderRadius: "50%",
                                backgroundColor: LANG_COLORS[idx % LANG_COLORS.length],
                                display: "inline-block",
                              }}
                            />
                            {lang} ({((bytes / totalBytes) * 100).toFixed(1)}%)
                          </span>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <p className="rx-muted" style={{ marginTop: 0 }}>No language breakdown returned yet.</p>
                  )}

                  <div style={{ fontSize: 12, fontWeight: 600, color: "var(--rx-text-muted)", marginBottom: 8 }}>
                    TRACKED BRANCHES ({branches.length})
                  </div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                    {branches.map((br) => (
                      <span key={br.id} className="rx-mono-chip">
                        <GitBranch size={11} />
                        {br.name}
                        {br.is_default ? " (default)" : ""}
                      </span>
                    ))}
                  </div>
                </div>
              </section>

              <section className="rx-card">
                <div className="rx-card-header">
                  <h2 className="rx-h3">Review Configuration</h2>
                </div>
                <form className="rx-card-body" onSubmit={handleSaveSettings}>
                  <div style={{ display: "flex", flexDirection: "column", gap: 12, marginBottom: 16 }}>
                    <label className="rx-checkbox-row">
                      <input
                        type="checkbox"
                        checked={autoAnalyze}
                        disabled={!isAdmin}
                        onChange={(e) => setAutoAnalyze(e.target.checked)}
                      />
                      <div>
                        <div style={{ fontWeight: 600, fontSize: 13 }}>Auto-analyze pull requests</div>
                        <div className="rx-muted" style={{ fontSize: 12 }}>
                          Automatically queue static analysis when GitHub pull request webhooks arrive.
                        </div>
                      </div>
                    </label>
                    <label className="rx-checkbox-row">
                      <input
                        type="checkbox"
                        checked={aiEnabled}
                        disabled={!isAdmin}
                        onChange={(e) => setAiEnabled(e.target.checked)}
                      />
                      <div>
                        <div style={{ fontWeight: 600, fontSize: 13 }}>Allow AI-assisted review</div>
                        <div className="rx-muted" style={{ fontSize: 12 }}>
                          Requires backend AI_ENABLED=true and a configured Groq or Gemini key. AI findings are always labeled advisory.
                        </div>
                      </div>
                    </label>
                  </div>
                  {isAdmin && (
                    <Button type="submit" size="sm" disabled={saving}>
                      {saving ? "Saving..." : "Save Configuration"}
                    </Button>
                  )}
                </form>
              </section>
            </div>
          )}

          {tab === "prs" && (
            <section className="rx-card">
              {prs.length === 0 ? (
                <EmptyState
                  icon={GitPullRequest}
                  title="No pull requests synced"
                  description="Click Sync Now to retrieve pull requests, commits, and changed files from GitHub."
                />
              ) : (
                <div className="rx-table-wrap">
                  <table className="rx-table">
                    <thead>
                      <tr>
                        <th>Pull Request</th>
                        <th>State</th>
                        <th>Author</th>
                        <th>Changes</th>
                        <th>Updated</th>
                      </tr>
                    </thead>
                    <tbody>
                      {prs.map((pr) => (
                        <tr key={pr.id}>
                          <td>
                            <Link to={`/o/${orgSlug}/repositories/${repo.id}/pulls/${pr.number}`} style={{ fontWeight: 600, color: "var(--rx-text)" }}>
                              #{pr.number} {pr.title}
                            </Link>
                          </td>
                          <td>
                            <Badge variant={pr.state === "open" ? "success" : pr.state === "merged" ? "indigo" : "default"}>
                              {pr.state}
                            </Badge>
                          </td>
                          <td className="rx-mono">{pr.author_login || "—"}</td>
                          <td className="rx-mono">
                            <span style={{ color: "var(--rx-success)" }}>+{pr.additions}</span>{" "}
                            <span style={{ color: "var(--rx-critical)" }}>-{pr.deletions}</span>
                          </td>
                          <td className="rx-muted">
                            {pr.github_updated_at ? new Date(pr.github_updated_at).toLocaleString() : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}

          {tab === "analysis" && (
            runs.length === 0 ? (
              <section className="rx-card">
                <EmptyState
                  icon={ShieldCheck}
                  title="No analysis runs yet"
                  description={`Click Analyze Repository to scan the ${repo.default_branch} branch with Ruff, Bandit, Radon, Secret Scanner, Custom Rules, and Google OSV API — even if this repo has zero pull requests.`}
                  action={canSync ? <Button size="sm" onClick={handleAnalyzeRepo}>Analyze Repository</Button> : null}
                />
              </section>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                {runs.map((run) => (
                  <section key={run.id} className="rx-card">
                    <div className="rx-card-header">
                      <div className="rx-row" style={{ gap: 10, flexWrap: "wrap" }}>
                        <Badge variant={run.status === "completed" ? "success" : run.status === "failed" ? "critical" : run.status === "partially_completed" ? "medium" : "indigo"}>
                          {run.status.replace("_", " ")}
                        </Badge>
                        <span className="rx-mono-chip">{run.commit_sha || repo.default_branch}</span>
                        <span className="rx-muted" style={{ fontSize: 12 }}>
                          {run.pull_request_number ? `PR #${run.pull_request_number}` : "Full Repo Scan"} · {new Date(run.created_at).toLocaleString()}
                        </span>
                      </div>
                      <div className="rx-row">
                        {run.risk_score !== null && <span className="rx-mono-chip">Risk: {run.risk_score}/100</span>}
                        <Link to={`/o/${orgSlug}/quality`} className="rx-btn rx-btn-secondary rx-btn-sm">Quality</Link>
                        <Link to={`/o/${orgSlug}/findings`} className="rx-btn rx-btn-secondary rx-btn-sm">Findings</Link>
                      </div>
                    </div>
                    <div className="rx-card-body">
                      {run.error_message && <div className="rx-alert rx-alert-error">{run.error_message}</div>}
                      <div className="rx-row" style={{ gap: 16, flexWrap: "wrap", marginBottom: run.tool_executions?.length ? 12 : 0 }}>
                        <span className="rx-muted" style={{ fontSize: 12.5 }}>Files: <strong style={{ color: "var(--rx-text)" }}>{run.summary_metrics?.files_analyzed ?? 0}</strong></span>
                        <span className="rx-muted" style={{ fontSize: 12.5 }}>Findings: <strong style={{ color: "var(--rx-text)" }}>{run.summary_metrics?.total_findings ?? 0}</strong></span>
                        <span className="rx-muted" style={{ fontSize: 12.5 }}>OSV Scan: <strong style={{ color: "var(--rx-text)" }}>{run.osv_scan_status}</strong></span>
                      </div>
                      {run.tool_executions?.length > 0 && (
                        <div className="rx-table-wrap">
                          <table className="rx-table">
                            <thead>
                              <tr>
                                <th>Tool</th>
                                <th>Status</th>
                                <th>Findings</th>
                                <th>Duration</th>
                                <th>Notes</th>
                              </tr>
                            </thead>
                            <tbody>
                              {run.tool_executions.map((te) => (
                                <tr key={te.id}>
                                  <td className="rx-mono" style={{ fontWeight: 500, color: "var(--rx-text)" }}>{te.tool_name}</td>
                                  <td><Badge variant={te.status === "succeeded" ? "success" : te.status === "failed" ? "critical" : "default"}>{te.status.replace("_", " ")}</Badge></td>
                                  <td className="rx-mono">{te.findings_count}</td>
                                  <td className="rx-mono">{te.duration_ms} ms</td>
                                  <td className="rx-muted" style={{ fontSize: 12 }}>{te.error_detail || "—"}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  </section>
                ))}
              </div>
            )
          )}

          {tab === "permissions" && isAdmin && (
            <section className="rx-card">
              <div className="rx-card-header">
                <h2 className="rx-h3">Repository Permission Overrides</h2>
              </div>
              <div className="rx-card-body">
                <form onSubmit={handleUpsertPerm} className="rx-filter-bar">
                  <select className="rx-select" style={{ maxWidth: 280 }} value={selectedUserId} onChange={(e) => setSelectedUserId(e.target.value)} required>
                    <option value="">Select organization member...</option>
                    {members.map((m) => (
                      <option key={m.user.id} value={m.user.id}>
                        {m.user.full_name} ({m.user.email})
                      </option>
                    ))}
                  </select>
                  <select className="rx-select" style={{ maxWidth: 180 }} value={selectedAccess} onChange={(e) => setSelectedAccess(e.target.value)}>
                    <option value="read">Read</option>
                    <option value="write">Write / Analyze</option>
                    <option value="admin">Admin</option>
                  </select>
                  <Button type="submit" size="sm">Set Override</Button>
                </form>

                {perms.length === 0 ? (
                  <p className="rx-muted" style={{ margin: 0 }}>No per-repository overrides set. Members inherit their organization role.</p>
                ) : (
                  <div className="rx-table-wrap">
                    <table className="rx-table">
                      <thead>
                        <tr>
                          <th>Member</th>
                          <th>Access Level</th>
                          <th style={{ textAlign: "right" }}>Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {perms.map((p) => (
                          <tr key={p.id}>
                            <td>
                              <div style={{ fontWeight: 600, color: "var(--rx-text)" }}>{p.user.full_name}</div>
                              <div className="rx-muted" style={{ fontSize: 12 }}>{p.user.email}</div>
                            </td>
                            <td><Badge>{p.access_level}</Badge></td>
                            <td style={{ textAlign: "right" }}>
                              <Button variant="ghost" size="sm" onClick={() => handleRemovePerm(p.user.id)}>Remove</Button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </section>
          )}
        </>
      )}

      <ConfirmDialog
        open={confirmDelete}
        title="Disconnect repository?"
        description={`Disconnecting ${repo?.full_name} will delete its synced pull requests, commits, and changed file metadata inside ReviewX. It will not modify GitHub.`}
        confirmLabel="Disconnect"
        loading={deleting}
        onCancel={() => setConfirmDelete(false)}
        onConfirm={handleDelete}
      />
    </AppShell>
  );
}
