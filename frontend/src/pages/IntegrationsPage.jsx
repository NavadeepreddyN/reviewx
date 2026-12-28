import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { CheckCircle2, Download, KeyRound, Plus, RefreshCw, Shield, Trash2, Webhook, X, XCircle } from "lucide-react";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { EmptyState } from "../components/EmptyState";
import { useToast } from "../context/ToastContext";
import { useAuth } from "../hooks/useAuth";
import { AppShell } from "../layouts/AppShell";
import { api } from "../services/api";

export function IntegrationsPage() {
  const { orgSlug } = useParams();
  const { organizations } = useAuth();
  const toast = useToast();
  const activeOrg = organizations.find((o) => o.slug === orgSlug);
  const isAdmin = ["owner", "admin"].includes(activeOrg?.my_role);

  const [tab, setTab] = useState(isAdmin ? "connections" : "status");
  const [statusData, setStatusData] = useState(null);
  const [connections, setConnections] = useState([]);
  const [webhooks, setWebhooks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Connect GitHub form state
  const [showConnectForm, setShowConnectForm] = useState(false);
  const [label, setLabel] = useState("");
  const [accessToken, setAccessToken] = useState("");
  const [webhookSecret, setWebhookSecret] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Import modal state
  const [importConn, setImportConn] = useState(null);
  const [availableRepos, setAvailableRepos] = useState([]);
  const [loadingRepos, setLoadingRepos] = useState(false);
  const [importingName, setImportingName] = useState("");

  // Delete confirmation
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const st = await api.get(`/orgs/${orgSlug}/integrations/status/`);
      setStatusData(st);
      if (isAdmin) {
        const [connRes, hookRes] = await Promise.all([
          api.get(`/orgs/${orgSlug}/integrations/github/`),
          api.get(`/orgs/${orgSlug}/integrations/webhooks/`),
        ]);
        setConnections(connRes.results || []);
        setWebhooks(hookRes.results || []);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgSlug, isAdmin]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleConnect = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api.post(`/orgs/${orgSlug}/integrations/github/`, {
        label,
        access_token: accessToken,
        webhook_secret: webhookSecret,
      });
      toast.push("GitHub connection verified and saved securely.", "success");
      setLabel("");
      setAccessToken("");
      setWebhookSecret("");
      setShowConnectForm(false);
      await loadData();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerify = async (connId) => {
    try {
      await api.post(`/orgs/${orgSlug}/integrations/github/${connId}/verify/`);
      toast.push("GitHub token verified.", "success");
      await loadData();
    } catch (err) {
      toast.push(err.message, "error");
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await api.delete(`/orgs/${orgSlug}/integrations/github/${deleteTarget.id}/`);
      toast.push("GitHub connection removed.", "success");
      setDeleteTarget(null);
      await loadData();
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setDeleting(false);
    }
  };

  const openImportModal = async (conn) => {
    setImportConn(conn);
    setAvailableRepos([]);
    setLoadingRepos(true);
    try {
      const res = await api.get(`/orgs/${orgSlug}/integrations/github/${conn.id}/available-repos/`);
      setAvailableRepos(res.results || []);
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setLoadingRepos(false);
    }
  };

  const handleImportRepo = async (fullName) => {
    if (!importConn) return;
    setImportingName(fullName);
    try {
      const res = await api.post(`/orgs/${orgSlug}/repos/import/`, {
        connection_id: importConn.id,
        full_name: fullName,
        sync_pull_requests: true,
        register_webhook: false,
      });
      toast.push(
        `Imported ${fullName} (${res.synced_pull_requests || 0} PRs synced).`,
        "success"
      );
      setAvailableRepos((prev) =>
        prev.map((r) => (r.full_name === fullName ? { ...r, already_imported: true } : r))
      );
      if (res.warning) {
        toast.push(res.warning, "info", 6000);
      }
      await loadData();
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setImportingName("");
    }
  };

  return (
    <AppShell title="Integrations">
      <div className="rx-page-header">
        <div>
          <h1 className="rx-h1">Integrations</h1>
          <p className="rx-subtitle">
            Manage encrypted GitHub connections, webhook delivery logs, and real analyzer availability.
          </p>
        </div>
        {isAdmin && (
          <Button onClick={() => setShowConnectForm((v) => !v)}>
            <Plus size={15} />
            Connect GitHub
          </Button>
        )}
      </div>

      {error && <div className="rx-alert rx-alert-error">{error}</div>}

      <div className="rx-tabs" role="tablist">
        {isAdmin && (
          <button
            type="button"
            className={`rx-tab ${tab === "connections" ? "is-active" : ""}`}
            onClick={() => setTab("connections")}
          >
            GitHub Connections
          </button>
        )}
        <button
          type="button"
          className={`rx-tab ${tab === "status" ? "is-active" : ""}`}
          onClick={() => setTab("status")}
        >
          Provider &amp; Tool Status
        </button>
        {isAdmin && (
          <button
            type="button"
            className={`rx-tab ${tab === "webhooks" ? "is-active" : ""}`}
            onClick={() => setTab("webhooks")}
          >
            Webhook Events
          </button>
        )}
      </div>

      {showConnectForm && isAdmin && (
        <section className="rx-card" style={{ marginBottom: 20 }}>
          <div className="rx-card-header">
            <h2 className="rx-h3">Connect GitHub Access Token</h2>
            <button type="button" className="rx-icon-btn" onClick={() => setShowConnectForm(false)} aria-label="Close">
              <X size={16} />
            </button>
          </div>
          <form className="rx-card-body" onSubmit={handleConnect}>
            <p className="rx-muted" style={{ marginTop: 0, marginBottom: 16 }}>
              Tokens are verified with GitHub and encrypted at rest using Fernet. They are never returned to the browser.
            </p>
            <div className="rx-grid-2">
              <div className="rx-field">
                <label className="rx-label" htmlFor="gh-label">Connection Label</label>
                <input
                  id="gh-label"
                  className="rx-input"
                  required
                  placeholder="e.g., Acme Engineering PAT"
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                />
              </div>
              <div className="rx-field">
                <label className="rx-label" htmlFor="gh-secret">Webhook Secret (optional)</label>
                <input
                  id="gh-secret"
                  type="password"
                  className="rx-input"
                  placeholder="Leave blank to auto-generate HMAC secret"
                  value={webhookSecret}
                  onChange={(e) => setWebhookSecret(e.target.value)}
                />
              </div>
            </div>
            <div className="rx-field">
              <label className="rx-label" htmlFor="gh-token">GitHub Personal Access Token</label>
              <input
                id="gh-token"
                type="password"
                className="rx-input rx-mono"
                required
                placeholder="ghp_..."
                value={accessToken}
                onChange={(e) => setAccessToken(e.target.value)}
              />
            </div>
            <div className="rx-row" style={{ justifyContent: "flex-end" }}>
              <Button variant="secondary" type="button" onClick={() => setShowConnectForm(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={submitting}>
                {submitting ? "Verifying..." : "Verify & Save Connection"}
              </Button>
            </div>
          </form>
        </section>
      )}

      {tab === "connections" && isAdmin && (
        <section className="rx-card">
          <div className="rx-card-header">
            <h2 className="rx-h3">GitHub Connections</h2>
            <Button variant="secondary" size="sm" onClick={loadData}>
              <RefreshCw size={14} />
              Refresh
            </Button>
          </div>
          {loading ? (
            <div className="rx-card-body"><span className="rx-skeleton" style={{ height: 56 }} /></div>
          ) : connections.length === 0 ? (
            <EmptyState
              icon={KeyRound}
              title="No GitHub connections yet"
              description="Connect a GitHub personal access token to discover repositories, synchronize pull requests, and verify webhooks."
              action={<Button onClick={() => setShowConnectForm(true)}>Connect GitHub</Button>}
            />
          ) : (
            <div className="rx-table-wrap">
              <table className="rx-table">
                <thead>
                  <tr>
                    <th>Label</th>
                    <th>GitHub Account</th>
                    <th>Token Hint</th>
                    <th>Status</th>
                    <th>Repos</th>
                    <th>Rate Limit</th>
                    <th style={{ textAlign: "right" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {connections.map((conn) => (
                    <tr key={conn.id}>
                      <td style={{ color: "var(--rx-text)", fontWeight: 600 }}>{conn.label}</td>
                      <td className="rx-mono">{conn.github_login || "—"}</td>
                      <td className="rx-mono">{conn.token_hint}</td>
                      <td>
                        <Badge variant={conn.status === "active" ? "success" : "critical"}>
                          {conn.status}
                        </Badge>
                      </td>
                      <td className="rx-mono">{conn.repository_count}</td>
                      <td className="rx-mono">{conn.rate_limit_remaining ?? "—"}</td>
                      <td style={{ textAlign: "right" }}>
                        <div className="rx-row" style={{ justifyContent: "flex-end" }}>
                          <Button variant="secondary" size="sm" onClick={() => openImportModal(conn)}>
                            <Download size={13} />
                            Import Repos
                          </Button>
                          <Button variant="ghost" size="sm" onClick={() => handleVerify(conn.id)}>
                            <RefreshCw size={13} />
                            Verify
                          </Button>
                          <Button variant="danger" size="sm" onClick={() => setDeleteTarget(conn)}>
                            <Trash2 size={13} />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === "status" && (
        <div className="rx-grid-2">
          <section className="rx-card">
            <div className="rx-card-header">
              <h2 className="rx-h3">External Integrations</h2>
            </div>
            <div className="rx-card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {loading || !statusData ? (
                <span className="rx-skeleton" style={{ height: 120 }} />
              ) : (
                <>
                  <StatusRow
                    label="GitHub REST & Webhooks"
                    ok={statusData.github.configured}
                    detail={
                      statusData.github.configured
                        ? `${statusData.github.active_connections} active connection(s)`
                        : "Not connected"
                    }
                  />
                  <StatusRow
                    label="Google OSV Vulnerability API"
                    ok={statusData.osv.configured}
                    detail="Public HTTPS batch endpoint configured"
                  />
                  <StatusRow
                    label="SonarQube Community Build"
                    ok={statusData.sonarqube.configured}
                    detail={statusData.sonarqube.configured ? "Configured via backend env" : "Not configured (optional)"}
                  />
                  <StatusRow
                    label="AI Provider Adapter"
                    ok={statusData.ai_provider.enabled && statusData.ai_provider.api_key_configured}
                    detail={
                      statusData.ai_provider.enabled
                        ? `${statusData.ai_provider.provider} · ${statusData.ai_provider.model || "no model set"} · key ${
                            statusData.ai_provider.api_key_configured ? "configured" : "missing"
                          }`
                        : `Disabled (provider: ${statusData.ai_provider.provider})`
                    }
                  />
                </>
              )}
            </div>
          </section>

          <section className="rx-card">
            <div className="rx-card-header">
              <h2 className="rx-h3">Local Static Analysis Tools</h2>
            </div>
            <div className="rx-card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {loading || !statusData ? (
                <span className="rx-skeleton" style={{ height: 120 }} />
              ) : (
                Object.entries(statusData.analyzers || {}).map(([name, info]) => (
                  <StatusRow
                    key={name}
                    label={name.charAt(0).toUpperCase() + name.slice(1)}
                    ok={info.available}
                    detail={info.available ? `Binary detected (${info.binary})` : "Not installed on host yet (Phase 3)"}
                  />
                ))
              )}
            </div>
          </section>
        </div>
      )}

      {tab === "webhooks" && isAdmin && (
        <section className="rx-card">
          <div className="rx-card-header">
            <h2 className="rx-h3">Webhook Delivery Log</h2>
            <span className="rx-mono-chip">POST /api/v1/integrations/github/webhooks/</span>
          </div>
          {webhooks.length === 0 ? (
            <EmptyState
              icon={Webhook}
              title="No webhook deliveries recorded"
              description="Every delivery is HMAC-SHA256 verified and deduplicated using the X-GitHub-Delivery UUID."
            />
          ) : (
            <div className="rx-table-wrap">
              <table className="rx-table">
                <thead>
                  <tr>
                    <th>Delivery ID</th>
                    <th>Repository</th>
                    <th>Event</th>
                    <th>Signature</th>
                    <th>Status</th>
                    <th>Received</th>
                  </tr>
                </thead>
                <tbody>
                  {webhooks.map((ev) => (
                    <tr key={ev.id}>
                      <td className="rx-mono" style={{ fontSize: 12 }}>{ev.delivery_id.slice(0, 12)}…</td>
                      <td className="rx-mono">{ev.repository_name || "—"}</td>
                      <td>
                        <span className="rx-mono">{ev.event_type}</span>
                        {ev.action ? <span className="rx-muted"> · {ev.action}</span> : null}
                      </td>
                      <td>
                        <Badge variant={ev.signature_valid ? "success" : "critical"}>
                          {ev.signature_valid ? "Valid" : "Invalid"}
                        </Badge>
                      </td>
                      <td>
                        <Badge variant={ev.processing_status === "processed" ? "success" : ev.processing_status === "rejected" ? "critical" : "default"}>
                          {ev.processing_status}
                        </Badge>
                      </td>
                      <td className="rx-muted">{new Date(ev.received_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {importConn && (
        <div className="rx-modal-backdrop" role="dialog" aria-modal="true">
          <div className="rx-modal rx-modal-lg">
            <div className="rx-modal-header">
              <div>
                <h3 className="rx-h3" style={{ margin: 0 }}>Import Repositories</h3>
                <p className="rx-muted" style={{ margin: 0, fontSize: 12 }}>
                  Connection: {importConn.label} ({importConn.github_login})
                </p>
              </div>
              <button type="button" className="rx-icon-btn" onClick={() => setImportConn(null)} aria-label="Close">
                <X size={16} />
              </button>
            </div>
            <div className="rx-modal-body" style={{ maxHeight: 420, overflowY: "auto", padding: 0 }}>
              {loadingRepos ? (
                <div style={{ padding: 20 }}><span className="rx-skeleton" style={{ height: 120 }} /></div>
              ) : availableRepos.length === 0 ? (
                <EmptyState icon={Shield} title="No repositories found" description="Check that this token has repo scope access." />
              ) : (
                <table className="rx-table">
                  <thead>
                    <tr>
                      <th>Repository</th>
                      <th>Language</th>
                      <th>Visibility</th>
                      <th style={{ textAlign: "right" }}>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {availableRepos.map((repo) => (
                      <tr key={repo.github_repo_id}>
                        <td className="rx-mono" style={{ color: "var(--rx-text)" }}>{repo.full_name}</td>
                        <td>{repo.language || "—"}</td>
                        <td><Badge>{repo.private ? "private" : "public"}</Badge></td>
                        <td style={{ textAlign: "right" }}>
                          {repo.already_imported ? (
                            <Badge variant="success">Imported</Badge>
                          ) : (
                            <Button
                              size="sm"
                              disabled={importingName === repo.full_name}
                              onClick={() => handleImportRepo(repo.full_name)}
                            >
                              {importingName === repo.full_name ? "Importing..." : "Import"}
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Remove GitHub connection?"
        description={`Removing "${deleteTarget?.label}" will unlink its repositories from future GitHub syncs until reconnected.`}
        confirmLabel="Remove Connection"
        loading={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
      />
    </AppShell>
  );
}

function StatusRow({ label, ok, detail }) {
  return (
    <div className="rx-row-between" style={{ padding: "8px 0", borderBottom: "1px solid var(--rx-border)" }}>
      <div>
        <div style={{ fontWeight: 600, fontSize: 13, color: "var(--rx-text)" }}>{label}</div>
        <div className="rx-muted" style={{ fontSize: 12 }}>{detail}</div>
      </div>
      {ok ? (
        <Badge variant="success"><CheckCircle2 size={12} /> Available</Badge>
      ) : (
        <Badge><XCircle size={12} /> Inactive</Badge>
      )}
    </div>
  );
}
