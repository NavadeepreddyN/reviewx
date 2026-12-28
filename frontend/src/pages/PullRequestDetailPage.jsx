import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ExternalLink, FileCode2, GitCommitHorizontal, Play, RefreshCw, ShieldCheck, XCircle } from "lucide-react";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { EmptyState } from "../components/EmptyState";
import { useToast } from "../context/ToastContext";
import { useAuth } from "../hooks/useAuth";
import { AppShell } from "../layouts/AppShell";
import { api } from "../services/api";

const RUN_STATUS_VARIANT = {
  pending: "default",
  running: "indigo",
  completed: "success",
  partially_completed: "medium",
  failed: "critical",
  cancelled: "default",
};

const TOOL_STATUS_VARIANT = {
  succeeded: "success",
  failed: "critical",
  unavailable: "medium",
  not_configured: "default",
  skipped: "default",
};

function renderPatchLines(patch) {
  if (!patch) {
    return (
      <div style={{ padding: 16 }} className="rx-muted">
        No textual patch available for this file (binary, large file, or empty diff).
      </div>
    );
  }
  const lines = patch.split("\n");
  return (
    <pre className="rx-diff-code">
      {lines.map((line, idx) => {
        let cls = "rx-diff-line";
        if (line.startsWith("+") && !line.startsWith("+++")) cls += " rx-diff-line-add";
        else if (line.startsWith("-") && !line.startsWith("---")) cls += " rx-diff-line-del";
        else if (line.startsWith("@@")) cls += " rx-diff-line-hunk";
        return (
          <span key={idx} className={cls}>
            {line || " "}
          </span>
        );
      })}
    </pre>
  );
}

export function PullRequestDetailPage() {
  const { orgSlug, repoId, prNumber } = useParams();
  const { organizations } = useAuth();
  const toast = useToast();
  const activeOrg = organizations.find((o) => o.slug === orgSlug);
  const canAnalyze = ["owner", "admin", "developer", "reviewer"].includes(activeOrg?.my_role);

  const [tab, setTab] = useState("files");
  const [pr, setPr] = useState(null);
  const [files, setFiles] = useState([]);
  const [commits, setCommits] = useState([]);
  const [runs, setRuns] = useState([]);
  const [selectedFileId, setSelectedFileId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState("");

  const loadRuns = useCallback(async () => {
    try {
      const res = await api.get(`/orgs/${orgSlug}/analysis-runs/?repo_id=${repoId}&pr_number=${prNumber}`);
      setRuns(res.results || []);
    } catch {
      /* handled softly */
    }
  }, [orgSlug, repoId, prNumber]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [prData, fileRes, commitRes, runRes] = await Promise.all([
        api.get(`/orgs/${orgSlug}/repos/${repoId}/pulls/${prNumber}/`),
        api.get(`/orgs/${orgSlug}/repos/${repoId}/pulls/${prNumber}/files/`),
        api.get(`/orgs/${orgSlug}/repos/${repoId}/pulls/${prNumber}/commits/`),
        api.get(`/orgs/${orgSlug}/analysis-runs/?repo_id=${repoId}&pr_number=${prNumber}`),
      ]);
      setPr(prData);
      const nextFiles = fileRes.results || [];
      setFiles(nextFiles);
      if (nextFiles.length > 0 && !selectedFileId) {
        setSelectedFileId(nextFiles[0].id);
      }
      setCommits(commitRes.results || []);
      setRuns(runRes.results || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgSlug, repoId, prNumber, selectedFileId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Lightweight conditional polling only while an analysis run is pending or running
  useEffect(() => {
    const hasActive = runs.some((r) => r.status === "pending" || r.status === "running");
    if (!hasActive) return undefined;
    const timer = window.setInterval(loadRuns, 3000);
    return () => window.clearInterval(timer);
  }, [runs, loadRuns]);

  const handleSync = async () => {
    setSyncing(true);
    try {
      await api.post(`/orgs/${orgSlug}/repos/${repoId}/pulls/${prNumber}/sync/`);
      toast.push("Pull request commits and changed files synced.", "success");
      setSelectedFileId(null);
      await loadData();
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setSyncing(false);
    }
  };

  const handleAnalyze = async () => {
    setAnalyzing(true);
    try {
      await api.post(`/orgs/${orgSlug}/repos/${repoId}/pulls/${prNumber}/analyze/`);
      toast.push("Analysis queued. Start run_analysis_worker to process pending jobs.", "success", 5000);
      setTab("runs");
      await loadRuns();
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleCancelRun = async (runId) => {
    try {
      await api.post(`/orgs/${orgSlug}/analysis-runs/${runId}/cancel/`);
      toast.push("Pending analysis run cancelled.", "info");
      await loadRuns();
    } catch (err) {
      toast.push(err.message, "error");
    }
  };

  const activeFile = files.find((f) => f.id === selectedFileId) || files[0];
  const latestRun = runs[0];

  return (
    <AppShell title={`PR #${prNumber}`}>
      <div style={{ marginBottom: 14 }}>
        <Link to={`/o/${orgSlug}/pull-requests`} className="rx-row" style={{ width: "fit-content", fontSize: 13 }}>
          <ArrowLeft size={14} />
          Back to Pull Requests
        </Link>
      </div>

      {error && <div className="rx-alert rx-alert-error">{error}</div>}

      {loading || !pr ? (
        <section className="rx-card rx-card-body"><span className="rx-skeleton" style={{ height: 140 }} /></section>
      ) : (
        <>
          <div className="rx-page-header">
            <div>
              <div className="rx-row" style={{ gap: 10, flexWrap: "wrap" }}>
                <h1 className="rx-h1" style={{ fontSize: 20 }}>
                  #{pr.number} {pr.title}
                </h1>
                <Badge variant={pr.state === "open" ? "success" : pr.state === "merged" ? "indigo" : "default"}>
                  {pr.draft ? "draft" : pr.state}
                </Badge>
                {latestRun && (
                  <Badge variant={RUN_STATUS_VARIANT[latestRun.status] || "default"}>
                    Analysis: {latestRun.status.replace("_", " ")}
                  </Badge>
                )}
              </div>
              <div className="rx-row" style={{ gap: 8, marginTop: 8, flexWrap: "wrap" }}>
                <span className="rx-mono-chip">{pr.repository_name}</span>
                <span className="rx-mono-chip">{pr.base_branch} ← {pr.head_branch}</span>
                {pr.head_sha && <span className="rx-mono-chip">{pr.head_sha.slice(0, 7)}</span>}
                <span className="rx-mono" style={{ fontSize: 12.5 }}>
                  <span style={{ color: "var(--rx-success)" }}>+{pr.additions}</span>{" "}
                  <span style={{ color: "var(--rx-critical)" }}>-{pr.deletions}</span>
                </span>
              </div>
            </div>
            <div className="rx-row">
              {pr.html_url && (
                <a href={pr.html_url} target="_blank" rel="noreferrer" className="rx-btn rx-btn-secondary rx-btn-sm">
                  <ExternalLink size={14} />
                  GitHub
                </a>
              )}
              {canAnalyze && (
                <>
                  <Button variant="secondary" size="sm" onClick={handleSync} disabled={syncing}>
                    <RefreshCw size={14} />
                    {syncing ? "Syncing..." : "Sync PR"}
                  </Button>
                  <Button size="sm" onClick={handleAnalyze} disabled={analyzing}>
                    <Play size={14} />
                    {analyzing ? "Queueing..." : "Run Analysis"}
                  </Button>
                </>
              )}
            </div>
          </div>

          <div className="rx-tabs" role="tablist">
            <button type="button" className={`rx-tab ${tab === "files" ? "is-active" : ""}`} onClick={() => setTab("files")}>
              Changed Files ({files.length})
            </button>
            <button type="button" className={`rx-tab ${tab === "runs" ? "is-active" : ""}`} onClick={() => setTab("runs")}>
              Analysis Runs ({runs.length})
            </button>
            <button type="button" className={`rx-tab ${tab === "commits" ? "is-active" : ""}`} onClick={() => setTab("commits")}>
              Commits ({commits.length})
            </button>
          </div>

          {tab === "files" && (
            files.length === 0 ? (
              <section className="rx-card">
                <EmptyState
                  icon={FileCode2}
                  title="No changed files cached"
                  description="Click Sync PR to retrieve the latest changed files and diffs from GitHub."
                />
              </section>
            ) : (
              <div className="rx-diff-split">
                <div className="rx-diff-files">
                  {files.map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      className={`rx-diff-file-btn ${activeFile?.id === f.id ? "is-active" : ""}`}
                      onClick={() => setSelectedFileId(f.id)}
                    >
                      <div className="rx-row-between" style={{ width: "100%" }}>
                        <span
                          className="rx-mono"
                          style={{ fontSize: 12, color: "var(--rx-text)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
                        >
                          {f.file_path}
                        </span>
                        <Badge>{f.status}</Badge>
                      </div>
                      <div className="rx-row-between" style={{ width: "100%", fontSize: 11 }}>
                        <span className="rx-muted">{f.language}</span>
                        <span className="rx-mono">
                          <span style={{ color: "var(--rx-success)" }}>+{f.additions}</span>{" "}
                          <span style={{ color: "var(--rx-critical)" }}>-{f.deletions}</span>
                        </span>
                      </div>
                    </button>
                  ))}
                </div>
                <div className="rx-diff-pane">
                  {activeFile && (
                    <>
                      <div className="rx-diff-header">
                        <span>{activeFile.file_path}</span>
                        <div className="rx-row">
                          <Badge>{activeFile.language}</Badge>
                          {activeFile.patch_truncated && <Badge variant="medium">Truncated</Badge>}
                        </div>
                      </div>
                      {renderPatchLines(activeFile.patch)}
                    </>
                  )}
                </div>
              </div>
            )
          )}

          {tab === "runs" && (
            runs.length === 0 ? (
              <section className="rx-card">
                <EmptyState
                  icon={ShieldCheck}
                  title="No analysis runs recorded yet"
                  description="Click Run Analysis to queue static analysis, complexity metrics, secret scanning, and Google OSV dependency checks."
                  action={canAnalyze ? <Button size="sm" onClick={handleAnalyze}>Run Analysis</Button> : null}
                />
              </section>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                {runs.map((run) => (
                  <section key={run.id} className="rx-card">
                    <div className="rx-card-header">
                      <div className="rx-row" style={{ gap: 10, flexWrap: "wrap" }}>
                        <Badge variant={RUN_STATUS_VARIANT[run.status] || "default"}>
                          {run.status.replace("_", " ")}
                        </Badge>
                        {run.commit_sha && <span className="rx-mono-chip">{run.commit_sha.slice(0, 7)}</span>}
                        <span className="rx-muted" style={{ fontSize: 12 }}>
                          Triggered via {run.trigger_type} · {new Date(run.created_at).toLocaleString()}
                        </span>
                      </div>
                      <div className="rx-row">
                        {run.risk_score !== null && (
                          <span className="rx-mono-chip">Risk: {run.risk_score}/100</span>
                        )}
                        {run.status === "pending" && canAnalyze && (
                          <Button variant="ghost" size="sm" onClick={() => handleCancelRun(run.id)}>
                            <XCircle size={13} />
                            Cancel
                          </Button>
                        )}
                      </div>
                    </div>
                    <div className="rx-card-body">
                      {run.error_message && <div className="rx-alert rx-alert-error">{run.error_message}</div>}
                      <div className="rx-row" style={{ gap: 16, flexWrap: "wrap", marginBottom: run.tool_executions?.length ? 14 : 0 }}>
                        <span className="rx-muted" style={{ fontSize: 12.5 }}>
                          Files: <strong style={{ color: "var(--rx-text)" }}>{run.summary_metrics?.files_analyzed ?? 0}</strong>
                        </span>
                        <span className="rx-muted" style={{ fontSize: 12.5 }}>
                          Findings: <strong style={{ color: "var(--rx-text)" }}>{run.summary_metrics?.total_findings ?? 0}</strong>
                        </span>
                        <span className="rx-muted" style={{ fontSize: 12.5 }}>
                          OSV Scan: <strong style={{ color: "var(--rx-text)" }}>{run.osv_scan_status}</strong>
                        </span>
                        <span className="rx-muted" style={{ fontSize: 12.5 }}>
                          GitHub Check: <strong style={{ color: "var(--rx-text)" }}>{run.github_check_status || "—"}</strong>
                        </span>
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
                                  <td className="rx-mono" style={{ color: "var(--rx-text)", fontWeight: 500 }}>{te.tool_name}</td>
                                  <td><Badge variant={TOOL_STATUS_VARIANT[te.status] || "default"}>{te.status.replace("_", " ")}</Badge></td>
                                  <td className="rx-mono">{te.findings_count}</td>
                                  <td className="rx-mono">{te.duration_ms} ms</td>
                                  <td className="rx-muted" style={{ fontSize: 12 }}>{te.error_detail || "—"}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}

                      {run.ai_reviews?.length > 0 && run.ai_reviews.map((ai) => (
                        <div key={ai.id} className="rx-ai-panel">
                          <div className="rx-row-between" style={{ flexWrap: "wrap", gap: 8 }}>
                            <div className="rx-row" style={{ gap: 8 }}>
                              <Badge variant="indigo">AI Suggestion · Advisory</Badge>
                              <span className="rx-mono" style={{ fontSize: 12, color: "var(--rx-text)" }}>
                                {ai.provider || "ai"}{ai.model ? ` / ${ai.model}` : ""}
                              </span>
                            </div>
                            <div className="rx-row" style={{ gap: 8 }}>
                              <Badge variant={ai.status === "completed" ? "success" : ai.status === "disabled" ? "default" : "medium"}>
                                {ai.status.replace("_", " ")}
                              </Badge>
                              {ai.redactions_applied > 0 && (
                                <span className="rx-muted" style={{ fontSize: 11.5 }}>
                                  {ai.redactions_applied} secret(s) redacted
                                </span>
                              )}
                            </div>
                          </div>
                          {ai.summary && (
                            <p style={{ margin: "8px 0 0", fontSize: 13, color: "var(--rx-text)" }}>
                              {ai.summary}
                            </p>
                          )}
                          {ai.error_detail && (
                            <p className="rx-muted" style={{ margin: "6px 0 0", fontSize: 12 }}>
                              {ai.error_detail}
                            </p>
                          )}
                          {ai.recommendations?.map((rec, idx) => (
                            <div key={idx} className="rx-ai-rec">
                              <div className="rx-row-between" style={{ gap: 8, flexWrap: "wrap" }}>
                                <strong style={{ fontSize: 13, color: "var(--rx-text)" }}>{rec.title}</strong>
                                <div className="rx-row" style={{ gap: 6 }}>
                                  <Badge>{rec.severity}</Badge>
                                  <span className="rx-mono-chip">
                                    {rec.file_path}
                                    {rec.location_verified && rec.start_line ? `:${rec.start_line}` : " (file-level)"}
                                  </span>
                                </div>
                              </div>
                              <p className="rx-muted" style={{ margin: "6px 0", fontSize: 12.5 }}>{rec.description}</p>
                              {rec.remediation && (
                                <div style={{ fontSize: 12, color: "var(--rx-text)" }}>
                                  <strong>Suggested fix:</strong> {rec.remediation}
                                </div>
                              )}
                              <div className="rx-muted" style={{ fontSize: 11, marginTop: 4 }}>
                                Advisory suggestion — unverified; human review required.
                              </div>
                            </div>
                          ))}
                        </div>
                      ))}
                    </div>
                  </section>
                ))}
              </div>
            )
          )}

          {tab === "commits" && (
            <section className="rx-card">
              {commits.length === 0 ? (
                <EmptyState
                  icon={GitCommitHorizontal}
                  title="No commits cached"
                  description="Click Sync PR to retrieve commit history from GitHub."
                />
              ) : (
                <div className="rx-table-wrap">
                  <table className="rx-table">
                    <thead>
                      <tr>
                        <th>SHA</th>
                        <th>Message</th>
                        <th>Author</th>
                        <th>Date</th>
                      </tr>
                    </thead>
                    <tbody>
                      {commits.map((c) => (
                        <tr key={c.id}>
                          <td><span className="rx-mono-chip">{c.sha.slice(0, 7)}</span></td>
                          <td style={{ color: "var(--rx-text)" }}>{c.message.split("\n")[0]}</td>
                          <td className="rx-mono">{c.author_login || c.author_name || "—"}</td>
                          <td className="rx-muted">{c.committed_at ? new Date(c.committed_at).toLocaleString() : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
        </>
      )}
    </AppShell>
  );
}
