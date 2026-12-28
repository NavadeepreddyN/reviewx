import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Activity } from "lucide-react";
import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { StatCard } from "../components/StatCard";
import { AppShell } from "../layouts/AppShell";
import { api } from "../services/api";

export function CodeQualityPage() {
  const { orgSlug } = useParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    api
      .get(`/orgs/${orgSlug}/quality/`)
      .then((res) => setData(res))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [orgSlug]);

  const s = data?.summary;

  return (
    <AppShell title="Code Quality">
      <div className="rx-page-header">
        <div>
          <h1 className="rx-h1">Code Quality Intelligence</h1>
          <p className="rx-subtitle">
            Cyclomatic complexity, maintainability indicators, duplication, technical debt, and linting trends backed by PostgreSQL.
          </p>
        </div>
      </div>

      {error && <div className="rx-alert rx-alert-error">{error}</div>}

      <section className="rx-grid-4" style={{ marginBottom: 20 }}>
        <StatCard
          label="Lines of Code Analyzed"
          value={s?.total_lines_of_code ?? "—"}
          meta="Across Python, JS, HTML & CSS"
        />
        <StatCard
          label="Avg Cyclomatic Complexity"
          value={s?.avg_cyclomatic_complexity ?? "—"}
          meta={s?.max_cyclomatic_complexity != null ? `Peak: ${s.max_cyclomatic_complexity}` : "Python Radon metric"}
        />
        <StatCard
          label="Maintainability Index"
          value={s?.avg_maintainability_index ?? "—"}
          meta="Scale 0–100 (higher is better)"
        />
        <StatCard
          label="Open Quality Findings"
          value={s?.open_quality_findings ?? "0"}
          meta="Style, complexity, maintainability, bugs"
        />
      </section>

      <section className="rx-card" style={{ marginBottom: 16 }}>
        <div className="rx-card-header">
          <h2 className="rx-h3">Analyzed Source Files (LOC &amp; Comments)</h2>
        </div>
        {loading ? (
          <div className="rx-card-body"><span className="rx-skeleton" style={{ height: 100 }} /></div>
        ) : !data?.file_metrics?.length ? (
          <EmptyState
            icon={Activity}
            title="No file metrics recorded yet"
            description="Open any repository and click Analyze Repository to measure lines of code, comments, complexity, and quality issues."
          />
        ) : (
          <div className="rx-table-wrap">
            <table className="rx-table">
              <thead>
                <tr>
                  <th>File</th>
                  <th>Repository</th>
                  <th>Code Lines</th>
                  <th>Comments</th>
                  <th>Total Lines</th>
                  <th>Measured</th>
                </tr>
              </thead>
              <tbody>
                {data.file_metrics.map((m) => (
                  <tr key={m.id}>
                    <td className="rx-mono" style={{ color: "var(--rx-text)", fontWeight: 500 }}>{m.file_path}</td>
                    <td className="rx-mono">{m.repository_name}</td>
                    <td className="rx-mono">{m.value}</td>
                    <td className="rx-mono">{m.details?.comment_lines ?? 0}</td>
                    <td className="rx-mono">{m.details?.total_lines ?? m.value}</td>
                    <td className="rx-muted">{new Date(m.measured_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="rx-card">
        <div className="rx-card-header">
          <h2 className="rx-h3">File Complexity Hotspots</h2>
        </div>
        {loading ? (
          <div className="rx-card-body"><span className="rx-skeleton" style={{ height: 100 }} /></div>
        ) : !data?.complexity_hotspots?.length ? (
          <EmptyState
            icon={Activity}
            title="No quality metrics recorded yet"
            description="Run an analysis on a Python or JavaScript pull request to capture real cyclomatic complexity and maintainability scores."
          />
        ) : (
          <div className="rx-table-wrap">
            <table className="rx-table">
              <thead>
                <tr>
                  <th>File</th>
                  <th>Repository</th>
                  <th>Avg CC</th>
                  <th>Max CC</th>
                  <th>Tool</th>
                  <th>Measured</th>
                </tr>
              </thead>
              <tbody>
                {data.complexity_hotspots.map((m) => (
                  <tr key={m.id}>
                    <td className="rx-mono" style={{ color: "var(--rx-text)" }}>{m.file_path || "aggregate"}</td>
                    <td className="rx-mono">{m.repository_name}</td>
                    <td className="rx-mono">
                      <Badge variant={m.value >= 15 ? "critical" : m.value >= 10 ? "medium" : "success"}>
                        {m.value}
                      </Badge>
                    </td>
                    <td className="rx-mono">{m.details?.max_complexity ?? "—"}</td>
                    <td><Badge>{m.source_tool}</Badge></td>
                    <td className="rx-muted">{new Date(m.measured_at).toLocaleString()}</td>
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
