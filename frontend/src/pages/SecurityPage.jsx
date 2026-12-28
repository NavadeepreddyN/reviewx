import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { StatCard } from "../components/StatCard";
import { AppShell } from "../layouts/AppShell";
import { api } from "../services/api";

const SEV_VARIANT = {
  critical: "critical",
  high: "high",
  medium: "medium",
  low: "low",
  unknown: "default",
};

export function SecurityPage() {
  const { orgSlug } = useParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    api
      .get(`/orgs/${orgSlug}/security/`)
      .then((res) => setData(res))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [orgSlug]);

  const s = data?.summary;

  return (
    <AppShell title="Security">
      <div className="rx-page-header">
        <div>
          <h1 className="rx-h1">Security Intelligence</h1>
          <p className="rx-subtitle">
            Static security findings, secret-pattern alerts, and dependency vulnerabilities verified via Google OSV API.
          </p>
        </div>
      </div>

      {error && <div className="rx-alert rx-alert-error">{error}</div>}

      <section className="rx-grid-4" style={{ marginBottom: 20 }}>
        <StatCard label="Open Security Findings" value={s?.open_security_findings ?? "0"} meta="Static + secret + dependency" />
        <StatCard label="Critical Findings" value={s?.critical_count ?? "0"} meta="Immediate remediation recommended" />
        <StatCard label="High Findings" value={s?.high_count ?? "0"} meta="Prioritize in current sprint" />
        <StatCard
          label="Google OSV Scan Status"
          value={(s?.latest_osv_scan_status || "never_scanned").replace("_", " ")}
          meta={s?.latest_osv_scan_at ? new Date(s.latest_osv_scan_at).toLocaleString() : "No manifest scan completed yet"}
        />
      </section>

      <section className="rx-card">
        <div className="rx-card-header">
          <h2 className="rx-h3">Dependency Vulnerabilities (Google OSV)</h2>
        </div>
        {loading ? (
          <div className="rx-card-body"><span className="rx-skeleton" style={{ height: 100 }} /></div>
        ) : !data?.vulnerabilities?.length ? (
          <EmptyState
            icon={ShieldAlert}
            title="No dependency vulnerabilities recorded"
            description="ReviewX never claims dependencies are clean before a scan completes. Trigger an analysis on a PR modifying requirements.txt, package-lock.json, or package.json."
          />
        ) : (
          <div className="rx-table-wrap">
            <table className="rx-table">
              <thead>
                <tr>
                  <th>Advisory</th>
                  <th>Package</th>
                  <th>Installed</th>
                  <th>Fixed In</th>
                  <th>Severity</th>
                  <th>Remediation</th>
                </tr>
              </thead>
              <tbody>
                {data.vulnerabilities.map((v) => (
                  <tr key={v.id}>
                    <td className="rx-mono" style={{ fontWeight: 600, color: "var(--rx-text)" }}>{v.vuln_id}</td>
                    <td>
                      <div className="rx-mono">{v.package_name}</div>
                      <div className="rx-muted" style={{ fontSize: 11 }}>{v.ecosystem} · {v.manifest_path}</div>
                    </td>
                    <td className="rx-mono">{v.installed_version}</td>
                    <td className="rx-mono">{v.fixed_version || "—"}</td>
                    <td><Badge variant={SEV_VARIANT[v.severity] || "default"}>{v.severity}</Badge></td>
                    <td style={{ fontSize: 12.5 }}>{v.remediation}</td>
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
