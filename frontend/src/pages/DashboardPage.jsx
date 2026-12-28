import React, { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Activity, FolderGit2, GitPullRequest, ShieldCheck } from "lucide-react";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { EmptyState } from "../components/EmptyState";
import { StatCard } from "../components/StatCard";
import { LineTrendChart } from "../components/TrendChart";
import { AppShell } from "../layouts/AppShell";
import { api } from "../services/api";

const RUN_BADGE = {
  pending: "default",
  running: "indigo",
  completed: "success",
  partially_completed: "medium",
  failed: "critical",
  cancelled: "default",
};

export function DashboardPage() {
  const { orgSlug } = useParams();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    setError("");
    api
      .get(`/orgs/${orgSlug}/analytics/dashboard/`)
      .then((res) => setData(res))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [orgSlug]);

  const k = data?.kpis;

  return (
    <AppShell title="Dashboard">
      <div className="rx-page-header">
        <div>
          <h1 className="rx-h1">Engineering Overview</h1>
          <p className="rx-subtitle">
            Real PostgreSQL-backed repository health, pull request reviews, and verified findings for your organization.
          </p>
        </div>
        <Button onClick={() => navigate(`/o/${orgSlug}/integrations`)}>
          <FolderGit2 size={15} />
          Connect Repository
        </Button>
      </div>

      {error && <div className="rx-alert rx-alert-error">{error}</div>}

      <section className="rx-grid-4" style={{ marginBottom: 20 }}>
        <StatCard
          label="Connected Repositories"
          value={loading ? "—" : k?.connected_repositories ?? 0}
          meta="Tracked in this organization"
        />
        <StatCard
          label="Pull Requests Reviewed"
          value={loading ? "—" : k?.pull_requests_reviewed ?? 0}
          meta={
            k?.analysis_success_rate != null
              ? `Analysis success rate: ${k.analysis_success_rate}%`
              : "No completed runs yet"
          }
        />
        <StatCard
          label="Open Findings"
          value={loading ? "—" : k?.open_findings ?? 0}
          meta="Status: Open or In Progress"
        />
        <StatCard
          label="Critical & High Findings"
          value={loading ? "—" : k?.critical_high_findings ?? 0}
          meta="Requiring prioritized review"
        />
      </section>

      <div className="rx-grid-2">
        <section className="rx-card">
          <div className="rx-card-header">
            <h2 className="rx-h3">Code Quality Trend (Maintainability)</h2>
          </div>
          {loading ? (
            <div className="rx-card-body"><span className="rx-skeleton" style={{ height: 160 }} /></div>
          ) : data?.quality_trend?.length ? (
            <div className="rx-card-body">
              <LineTrendChart data={data.quality_trend} color="#0F766E" />
            </div>
          ) : (
            <EmptyState
              icon={Activity}
              title="Awaiting first quality baseline"
              description="Trend lines populate strictly from persisted PostgreSQL analysis runs — never fabricated data."
            />
          )}
        </section>

        <section className="rx-card">
          <div className="rx-card-header">
            <h2 className="rx-h3">Security Findings Trend</h2>
          </div>
          {loading ? (
            <div className="rx-card-body"><span className="rx-skeleton" style={{ height: 160 }} /></div>
          ) : data?.security_trend?.length ? (
            <div className="rx-card-body">
              <LineTrendChart data={data.security_trend} color="#A67C00" />
            </div>
          ) : (
            <EmptyState
              icon={ShieldCheck}
              title="No security trend data yet"
              description="Connect GitHub, import a repository, and run your first pull request analysis to populate security telemetry."
            />
          )}
        </section>
      </div>

      <section className="rx-card" style={{ marginTop: 16 }}>
        <div className="rx-card-header">
          <h2 className="rx-h3">Recent Analysis History</h2>
          <Button variant="secondary" size="sm" onClick={() => navigate(`/o/${orgSlug}/pull-requests`)}>
            View Pull Requests
          </Button>
        </div>
        {loading ? (
          <div className="rx-card-body"><span className="rx-skeleton" style={{ height: 100 }} /></div>
        ) : !data?.recent_runs?.length ? (
          <EmptyState
            icon={GitPullRequest}
            title="No analysis runs yet"
            description="Every pull request analysis triggered manually or via GitHub webhook will appear here with exact status and risk score."
            action={
              <Button variant="secondary" onClick={() => navigate(`/o/${orgSlug}/integrations`)}>
                Configure GitHub Integration
              </Button>
            }
          />
        ) : (
          <div className="rx-table-wrap">
            <table className="rx-table">
              <thead>
                <tr>
                  <th>Repository</th>
                  <th>Pull Request</th>
                  <th>Status</th>
                  <th>Findings</th>
                  <th>Risk Score</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_runs.map((run) => (
                  <tr key={run.id}>
                    <td className="rx-mono" style={{ color: "var(--rx-text)" }}>{run.repository_name}</td>
                    <td>
                      {run.pull_request_number ? (
                        <Link to={`/o/${orgSlug}/repositories/${run.repository_id}/pulls/${run.pull_request_number}`} className="rx-mono">
                          #{run.pull_request_number}
                        </Link>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td><Badge variant={RUN_BADGE[run.status] || "default"}>{run.status.replace("_", " ")}</Badge></td>
                    <td className="rx-mono">{run.findings_count}</td>
                    <td className="rx-mono">{run.risk_score != null ? `${run.risk_score}/100` : "—"}</td>
                    <td className="rx-muted">{new Date(run.created_at).toLocaleString()}</td>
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
