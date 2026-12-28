import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Download, FolderGit2, GitBranch, Plus, RefreshCw, Search } from "lucide-react";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { EmptyState } from "../components/EmptyState";
import { useToast } from "../context/ToastContext";
import { useAuth } from "../hooks/useAuth";
import { AppShell } from "../layouts/AppShell";
import { api } from "../services/api";

export function RepositoriesPage() {
  const { orgSlug } = useParams();
  const navigate = useNavigate();
  const { organizations } = useAuth();
  const toast = useToast();
  const activeOrg = organizations.find((o) => o.slug === orgSlug);
  const isAdmin = ["owner", "admin"].includes(activeOrg?.my_role);
  const canSync = ["owner", "admin", "developer", "reviewer"].includes(activeOrg?.my_role);

  const [repos, setRepos] = useState([]);
  const [availableRepos, setAvailableRepos] = useState([]);
  const [activeConn, setActiveConn] = useState(null);
  const [loadingAvailable, setLoadingAvailable] = useState(false);
  const [importingName, setImportingName] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [syncingId, setSyncingId] = useState("");
  const [error, setError] = useState("");

  const loadAvailableFromGitHub = useCallback(
    async (conn) => {
      if (!conn) return;
      setLoadingAvailable(true);
      try {
        const res = await api.get(`/orgs/${orgSlug}/integrations/github/${conn.id}/available-repos/`);
        setAvailableRepos(res.results || []);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoadingAvailable(false);
      }
    },
    [orgSlug]
  );

  const loadRepos = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const qs = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
      const res = await api.get(`/orgs/${orgSlug}/repos/${qs}`);
      const list = res.results || [];
      setRepos(list);

      if (isAdmin) {
        const connRes = await api.get(`/orgs/${orgSlug}/integrations/github/`);
        const firstActive = (connRes.results || []).find((c) => c.status === "active") || null;
        setActiveConn(firstActive);
        if (firstActive) {
          await loadAvailableFromGitHub(firstActive);
        }
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgSlug, search, isAdmin, loadAvailableFromGitHub]);

  useEffect(() => {
    loadRepos();
  }, [loadRepos]);

  const handleSync = async (repoId, fullName) => {
    setSyncingId(repoId);
    try {
      const res = await api.post(`/orgs/${orgSlug}/repos/${repoId}/sync/`);
      toast.push(`Synced ${fullName} (${res.synced_pull_requests || 0} PRs updated).`, "success");
      await loadRepos();
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setSyncingId("");
    }
  };

  const handleImport = async (fullName) => {
    if (!activeConn) return;
    setImportingName(fullName);
    try {
      const res = await api.post(`/orgs/${orgSlug}/repos/import/`, {
        connection_id: activeConn.id,
        full_name: fullName,
        sync_pull_requests: true,
        register_webhook: false,
      });
      toast.push(`Imported ${fullName} (${res.synced_pull_requests || 0} PRs synced).`, "success");
      await loadRepos();
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setImportingName("");
    }
  };

  const unimportedRepos = availableRepos.filter((r) => !r.already_imported);
  const filteredUnimported = search.trim()
    ? unimportedRepos.filter(
        (r) =>
          r.full_name.toLowerCase().includes(search.trim().toLowerCase()) ||
          (r.language || "").toLowerCase().includes(search.trim().toLowerCase())
      )
    : unimportedRepos;

  return (
    <AppShell title="Repositories">
      <div className="rx-page-header">
        <div>
          <h1 className="rx-h1">Repositories</h1>
          <p className="rx-subtitle">
            Connected GitHub repositories, branch metadata, languages, and pull request synchronization.
          </p>
        </div>
        <Button variant="secondary" onClick={() => navigate(`/o/${orgSlug}/integrations`)}>
          <Plus size={15} />
          Manage Connections
        </Button>
      </div>

      {error && <div className="rx-alert rx-alert-error">{error}</div>}

      <div className="rx-filter-bar">
        <div style={{ position: "relative", minWidth: 260, flex: "0 1 320px" }}>
          <Search
            size={14}
            style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: "var(--rx-text-muted)" }}
          />
          <input
            className="rx-input"
            style={{ paddingLeft: 32 }}
            placeholder="Filter by repository or language..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      {repos.length > 0 && (
        <section className="rx-card" style={{ marginBottom: 20 }}>
          <div className="rx-card-header">
            <h2 className="rx-h3">Imported Repositories ({repos.length})</h2>
          </div>
          <div className="rx-table-wrap">
            <table className="rx-table">
              <thead>
                <tr>
                  <th>Repository</th>
                  <th>Language</th>
                  <th>Default Branch</th>
                  <th>Open PRs</th>
                  <th>Webhook</th>
                  <th>Last Synced</th>
                  <th style={{ textAlign: "right" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {repos.map((repo) => (
                  <tr key={repo.id}>
                    <td>
                      <Link
                        to={`/o/${orgSlug}/repositories/${repo.id}`}
                        className="rx-mono"
                        style={{ fontWeight: 600, color: "var(--rx-text)" }}
                      >
                        {repo.full_name}
                      </Link>
                      <div>
                        <Badge>{repo.visibility}</Badge>
                      </div>
                    </td>
                    <td>{repo.primary_language || "—"}</td>
                    <td>
                      <span className="rx-mono-chip">
                        <GitBranch size={11} />
                        {repo.default_branch}
                      </span>
                    </td>
                    <td className="rx-mono">{repo.open_pr_count} / {repo.pull_request_count}</td>
                    <td>
                      <Badge variant={repo.webhook_configured ? "success" : "default"}>
                        {repo.webhook_configured ? "Active" : "Manual"}
                      </Badge>
                    </td>
                    <td className="rx-muted">
                      {repo.last_synced_at ? new Date(repo.last_synced_at).toLocaleString() : "Never"}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      {canSync && (
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={syncingId === repo.id}
                          onClick={() => handleSync(repo.id, repo.full_name)}
                        >
                          <RefreshCw size={13} />
                          {syncingId === repo.id ? "Syncing..." : "Sync"}
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {loading ? (
        <section className="rx-card rx-card-body"><span className="rx-skeleton" style={{ height: 120 }} /></section>
      ) : activeConn ? (
        <section className="rx-card">
          <div className="rx-card-header">
            <div>
              <h2 className="rx-h3">Available on GitHub ({filteredUnimported.length})</h2>
              <p className="rx-muted" style={{ margin: 0, fontSize: 12 }}>
                Connected via {activeConn.label} ({activeConn.github_login})
              </p>
            </div>
            <Button variant="secondary" size="sm" onClick={() => loadAvailableFromGitHub(activeConn)} disabled={loadingAvailable}>
              <RefreshCw size={13} />
              Refresh
            </Button>
          </div>
          {loadingAvailable ? (
            <div className="rx-card-body"><span className="rx-skeleton" style={{ height: 100 }} /></div>
          ) : filteredUnimported.length === 0 ? (
            <EmptyState
              icon={FolderGit2}
              title={repos.length > 0 ? "All accessible repositories imported" : "No repositories found on GitHub"}
              description={
                repos.length > 0
                  ? "Every repository returned by your connected GitHub account is already imported into ReviewX."
                  : "Make sure you signed in with GitHub (granting repo access) or added a token with repo scope in Integrations."
              }
            />
          ) : (
            <div className="rx-table-wrap">
              <table className="rx-table">
                <thead>
                  <tr>
                    <th>Repository</th>
                    <th>Language</th>
                    <th>Default Branch</th>
                    <th>Visibility</th>
                    <th style={{ textAlign: "right" }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredUnimported.map((repo) => (
                    <tr key={repo.github_repo_id}>
                      <td>
                        <div className="rx-mono" style={{ fontWeight: 600, color: "var(--rx-text)" }}>{repo.full_name}</div>
                        {repo.description && <div className="rx-muted" style={{ fontSize: 12 }}>{repo.description}</div>}
                      </td>
                      <td>{repo.language || "—"}</td>
                      <td><span className="rx-mono-chip"><GitBranch size={11} />{repo.default_branch}</span></td>
                      <td><Badge>{repo.private ? "private" : "public"}</Badge></td>
                      <td style={{ textAlign: "right" }}>
                        <Button
                          size="sm"
                          disabled={importingName === repo.full_name}
                          onClick={() => handleImport(repo.full_name)}
                        >
                          <Download size={13} />
                          {importingName === repo.full_name ? "Importing..." : "Import"}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : repos.length === 0 ? (
        <section className="rx-card">
          <EmptyState
            icon={FolderGit2}
            title="No GitHub connection active"
            description="Sign out and sign back in with GitHub to automatically connect your repositories, or add a Personal Access Token in Integrations."
            action={
              <Button onClick={() => navigate(`/o/${orgSlug}/integrations`)}>
                Go to Integrations
              </Button>
            }
          />
        </section>
      ) : null}
    </AppShell>
  );
}
