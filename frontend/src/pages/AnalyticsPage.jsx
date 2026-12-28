import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { BarChart3 } from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { StatCard } from "../components/StatCard";
import { BarDistribution, LineTrendChart } from "../components/TrendChart";
import { AppShell } from "../layouts/AppShell";
import { api } from "../services/api";

const SEV_COLOR = {
  critical: "#B42318",
  high: "#C2410C",
  medium: "#B45309",
  low: "#175CD3",
  info: "#667085",
};

export function AnalyticsPage() {
  const { orgSlug } = useParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    api
      .get(`/orgs/${orgSlug}/analytics/`)
      .then((res) => setData(res))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [orgSlug]);

  const t = data?.totals;

  return (
    <AppShell title="Analytics">
      <div className="rx-page-header">
        <div>
          <h1 className="rx-h1">Engineering Analytics</h1>
          <p className="rx-subtitle">
            Trends, repository comparisons, severity/category distributions, and resolution history computed strictly from PostgreSQL.
          </p>
        </div>
      </div>

      {error && <div className="rx-alert rx-alert-error">{error}</div>}

      <section className="rx-grid-4" style={{ marginBottom: 20 }}>
        <StatCard label="Repositories" value={loading ? "—" : t?.repositories ?? 0} meta="Connected in org" />
        <StatCard label="Pull Requests" value={loading ? "—" : t?.pull_requests ?? 0} meta="Synced from GitHub" />
        <StatCard label="Analysis Runs" value={loading ? "—" : t?.analysis_runs ?? 0} meta="Total executions recorded" />
        <StatCard label="Findings Tracked" value={loading ? "—" : t?.findings ?? 0} meta={`${t?.vulnerabilities ?? 0} dependency CVEs`} />
      </section>

      <div className="rx-grid-2" style={{ marginBottom: 16 }}>
        <section className="rx-card">
          <div className="rx-card-header"><h2 className="rx-h3">Quality Trend (Maintainability Index)</h2></div>
          {data?.quality_trends?.length ? (
            <div className="rx-card-body">
              <LineTrendChart data={data.quality_trends.map((d) => ({ date: d.date, value: d.maintainability }))} color="#0F766E" />
            </div>
          ) : (
            <EmptyState icon={BarChart3} title="No quality trend yet" description="Requires completed Radon/SonarQube metrics." />
          )}
        </section>
        <section className="rx-card">
          <div className="rx-card-header"><h2 className="rx-h3">Resolution Trend</h2></div>
          {data?.resolution_trends?.length ? (
            <div className="rx-card-body">
              <LineTrendChart data={data.resolution_trends.map((d) => ({ date: d.date, value: d.resolved }))} color="#A67C00" />
            </div>
          ) : (
            <EmptyState icon={BarChart3} title="No resolved findings yet" description="Appears as findings transition to Resolved." />
          )}
        </section>
      </div>

      <div className="rx-grid-3" style={{ marginBottom: 16 }}>
        <section className="rx-card">
          <div className="rx-card-header"><h2 className="rx-h3">Severity Distribution</h2></div>
          <div className="rx-card-body">
            {data?.severity_distribution?.length ? (
              <BarDistribution
                items={data.severity_distribution.map((r) => ({ label: r.severity, count: r.count, color: SEV_COLOR[r.severity] || "#667085" }))}
              />
            ) : (
              <p className="rx-muted" style={{ margin: 0 }}>No findings recorded yet.</p>
            )}
          </div>
        </section>
        <section className="rx-card">
          <div className="rx-card-header"><h2 className="rx-h3">Source Distribution</h2></div>
          <div className="rx-card-body">
            {data?.source_distribution?.length ? (
              <BarDistribution items={data.source_distribution.map((r) => ({ label: r.source_type, count: r.count }))} color="#181612" />
            ) : (
              <p className="rx-muted" style={{ margin: 0 }}>No findings recorded yet.</p>
            )}
          </div>
        </section>
        <section className="rx-card">
          <div className="rx-card-header"><h2 className="rx-h3">Category Distribution</h2></div>
          <div className="rx-card-body">
            {data?.category_distribution?.length ? (
              <BarDistribution items={data.category_distribution.map((r) => ({ label: r.category, count: r.count }))} color="#0F766E" />
            ) : (
              <p className="rx-muted" style={{ margin: 0 }}>No findings recorded yet.</p>
            )}
          </div>
        </section>
      </div>

      <section className="rx-card">
        <div className="rx-card-header"><h2 className="rx-h3">Repository Comparison</h2></div>
        {!data?.repository_comparisons?.length ? (
          <EmptyState icon={BarChart3} title="No repositories to compare" description="Import repositories to compare findings, PR activity, and vulnerability exposure." />
        ) : (
          <div className="rx-table-wrap">
            <table className="rx-table">
              <thead>
                <tr>
                  <th>Repository</th>
                  <th>Language</th>
                  <th>PRs</th>
                  <th>Runs</th>
                  <th>Open Findings</th>
                  <th>Critical / High</th>
                  <th>CVEs</th>
                </tr>
              </thead>
              <tbody>
                {data.repository_comparisons.map((r) => (
                  <tr key={r.id}>
                    <td className="rx-mono" style={{ color: "var(--rx-text)", fontWeight: 600 }}>{r.full_name}</td>
                    <td>{r.primary_language}</td>
                    <td className="rx-mono">{r.pull_requests}</td>
                    <td className="rx-mono">{r.analysis_runs}</td>
                    <td className="rx-mono">{r.open_findings}</td>
                    <td className="rx-mono">{r.critical_high}</td>
                    <td className="rx-mono">{r.vulnerabilities}</td>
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
