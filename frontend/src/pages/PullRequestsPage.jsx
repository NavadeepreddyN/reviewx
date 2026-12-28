import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { GitPullRequest, Search } from "lucide-react";
import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { AppShell } from "../layouts/AppShell";
import { api } from "../services/api";

export function PullRequestsPage() {
  const { orgSlug } = useParams();
  const [prs, setPrs] = useState([]);
  const [repos, setRepos] = useState([]);
  const [stateFilter, setStateFilter] = useState("all");
  const [repoFilter, setRepoFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .get(`/orgs/${orgSlug}/repos/?page_size=100`)
      .then((res) => setRepos(res.results || []))
      .catch(() => setRepos([]));
  }, [orgSlug]);

  const loadPrs = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (stateFilter !== "all") params.set("state", stateFilter);
      if (repoFilter) params.set("repo_id", repoFilter);
      if (search.trim()) params.set("search", search.trim());
      const qs = params.toString() ? `?${params.toString()}` : "";
      const res = await api.get(`/orgs/${orgSlug}/pull-requests/${qs}`);
      setPrs(res.results || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgSlug, stateFilter, repoFilter, search]);

  useEffect(() => {
    loadPrs();
  }, [loadPrs]);

  return (
    <AppShell title="Pull Requests">
      <div className="rx-page-header">
        <div>
          <h1 className="rx-h1">Pull Requests</h1>
          <p className="rx-subtitle">
            Synchronized GitHub pull requests, branch diffs, commit history, and changed files.
          </p>
        </div>
      </div>

      {error && <div className="rx-alert rx-alert-error">{error}</div>}

      <div className="rx-tabs" role="tablist">
        {["all", "open", "merged", "closed"].map((st) => (
          <button
            key={st}
            type="button"
            className={`rx-tab ${stateFilter === st ? "is-active" : ""}`}
            onClick={() => setStateFilter(st)}
          >
            {st.charAt(0).toUpperCase() + st.slice(1)}
          </button>
        ))}
      </div>

      <div className="rx-filter-bar">
        <div style={{ position: "relative", minWidth: 240, flex: "0 1 300px" }}>
          <Search
            size={14}
            style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: "var(--rx-text-muted)" }}
          />
          <input
            className="rx-input"
            style={{ paddingLeft: 32 }}
            placeholder="Search PR title, author, or repo..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select className="rx-select" style={{ maxWidth: 240 }} value={repoFilter} onChange={(e) => setRepoFilter(e.target.value)}>
          <option value="">All repositories</option>
          {repos.map((r) => (
            <option key={r.id} value={r.id}>{r.full_name}</option>
          ))}
        </select>
      </div>

      <section className="rx-card">
        {loading ? (
          <div className="rx-card-body"><span className="rx-skeleton" style={{ height: 120 }} /></div>
        ) : prs.length === 0 ? (
          <EmptyState
            icon={GitPullRequest}
            title="No pull requests found"
            description="Import or sync a repository from GitHub to ingest pull requests, commits, and changed files."
          />
        ) : (
          <div className="rx-table-wrap">
            <table className="rx-table">
              <thead>
                <tr>
                  <th>Pull Request</th>
                  <th>Branches</th>
                  <th>State</th>
                  <th>Files</th>
                  <th>Diff</th>
                  <th>Author</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {prs.map((pr) => (
                  <tr key={pr.id}>
                    <td>
                      <Link
                        to={`/o/${orgSlug}/repositories/${pr.repository_id}/pulls/${pr.number}`}
                        style={{ fontWeight: 600, color: "var(--rx-text)" }}
                      >
                        {pr.title}
                      </Link>
                      <div className="rx-muted rx-mono" style={{ fontSize: 11.5 }}>
                        {pr.repository_name} #{pr.number}
                      </div>
                    </td>
                    <td>
                      <span className="rx-mono-chip">
                        {pr.base_branch} ← {pr.head_branch}
                      </span>
                    </td>
                    <td>
                      <Badge variant={pr.state === "open" ? "success" : pr.state === "merged" ? "indigo" : "default"}>
                        {pr.draft ? "draft" : pr.state}
                      </Badge>
                    </td>
                    <td className="rx-mono">{pr.changed_files_count}</td>
                    <td className="rx-mono" style={{ whiteSpace: "nowrap" }}>
                      <span style={{ color: "var(--rx-success)" }}>+{pr.additions}</span>{" "}
                      <span style={{ color: "var(--rx-critical)" }}>-{pr.deletions}</span>
                    </td>
                    <td className="rx-mono">{pr.author_login || "—"}</td>
                    <td className="rx-muted">
                      {pr.github_updated_at ? new Date(pr.github_updated_at).toLocaleDateString() : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </AppShell>
  );
}
