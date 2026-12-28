import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Bug, Search, X } from "lucide-react";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { EmptyState } from "../components/EmptyState";
import { useToast } from "../context/ToastContext";
import { useAuth } from "../hooks/useAuth";
import { AppShell } from "../layouts/AppShell";
import { api } from "../services/api";

const SEV_VARIANT = {
  critical: "critical",
  high: "high",
  medium: "medium",
  low: "low",
  info: "default",
};

const SOURCE_BADGE = {
  static_analyzer: { label: "Static", variant: "default" },
  security_scanner: { label: "Security", variant: "critical" },
  ai_suggestion: { label: "AI Advisory", variant: "indigo" },
  custom_rule: { label: "Custom Rule", variant: "teal" },
};

export function FindingsPage() {
  const { orgSlug } = useParams();
  const { organizations } = useAuth();
  const toast = useToast();
  const activeOrg = organizations.find((o) => o.slug === orgSlug);
  const canEdit = ["owner", "admin", "developer", "reviewer"].includes(activeOrg?.my_role);

  const [findings, setFindings] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [selected, setSelected] = useState(null);
  const [nextStatus, setNextStatus] = useState("open");
  const [statusReason, setStatusReason] = useState("");
  const [saving, setSaving] = useState(false);

  const loadFindings = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (statusFilter) params.set("status", statusFilter);
      if (severityFilter) params.set("severity", severityFilter);
      if (sourceFilter) params.set("source_type", sourceFilter);
      if (search.trim()) params.set("search", search.trim());
      const qs = params.toString() ? `?${params.toString()}` : "";
      const res = await api.get(`/orgs/${orgSlug}/findings/${qs}`);
      setFindings(res.results || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgSlug, statusFilter, severityFilter, sourceFilter, search]);

  useEffect(() => {
    loadFindings();
  }, [loadFindings]);

  const openDetail = async (id) => {
    try {
      const detail = await api.get(`/orgs/${orgSlug}/findings/${id}/`);
      setSelected(detail);
      setNextStatus(detail.status);
      setStatusReason(detail.status_reason || "");
    } catch (err) {
      toast.push(err.message, "error");
    }
  };

  const handleUpdate = async (e) => {
    e.preventDefault();
    if (!selected) return;
    setSaving(true);
    try {
      const updated = await api.patch(`/orgs/${orgSlug}/findings/${selected.id}/`, {
        status: nextStatus,
        status_reason: statusReason,
      });
      setSelected(updated);
      toast.push("Finding status updated.", "success");
      await loadFindings();
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppShell title="Findings">
      <div className="rx-page-header">
        <div>
          <h1 className="rx-h1">Findings Management</h1>
          <p className="rx-subtitle">
            Deduplicated findings across static analyzers, security scanners, custom rules, and advisory AI suggestions.
          </p>
        </div>
      </div>

      {error && <div className="rx-alert rx-alert-error">{error}</div>}

      <div className="rx-filter-bar">
        <div style={{ position: "relative", minWidth: 220, flex: "0 1 280px" }}>
          <Search
            size={14}
            style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: "var(--rx-text-muted)" }}
          />
          <input
            className="rx-input"
            style={{ paddingLeft: 32 }}
            placeholder="Search title, file, or rule..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select className="rx-select" style={{ maxWidth: 160 }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All statuses</option>
          <option value="open">Open</option>
          <option value="in_progress">In Progress</option>
          <option value="resolved">Resolved</option>
          <option value="ignored">Ignored</option>
        </select>
        <select className="rx-select" style={{ maxWidth: 150 }} value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
          <option value="">All severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
          <option value="info">Info</option>
        </select>
        <select className="rx-select" style={{ maxWidth: 170 }} value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)}>
          <option value="">All sources</option>
          <option value="static_analyzer">Static Analyzer</option>
          <option value="security_scanner">Security Scanner</option>
          <option value="custom_rule">Custom Rule</option>
          <option value="ai_suggestion">AI Advisory</option>
        </select>
      </div>

      <section className="rx-card">
        {loading ? (
          <div className="rx-card-body"><span className="rx-skeleton" style={{ height: 140 }} /></div>
        ) : findings.length === 0 ? (
          <EmptyState
            icon={Bug}
            title="No findings match current filters"
            description="Findings appear automatically after running an analysis on a pull request. Duplicate detections across revisions are tracked via occurrence history."
          />
        ) : (
          <div className="rx-table-wrap">
            <table className="rx-table">
              <thead>
                <tr>
                  <th>Finding</th>
                  <th>Severity</th>
                  <th>Source</th>
                  <th>Status</th>
                  <th>Occurrences</th>
                  <th>Last Seen</th>
                </tr>
              </thead>
              <tbody>
                {findings.map((f) => {
                  const src = SOURCE_BADGE[f.source_type] || SOURCE_BADGE.static_analyzer;
                  return (
                    <tr key={f.id} style={{ cursor: "pointer" }} onClick={() => openDetail(f.id)}>
                      <td>
                        <div style={{ fontWeight: 600, color: "var(--rx-text)" }}>{f.title}</div>
                        <div className="rx-muted rx-mono" style={{ fontSize: 11.5 }}>
                          {f.repository_name} · {f.file_path || "repo"}
                          {f.line_number ? `:${f.line_number}` : ""}
                        </div>
                      </td>
                      <td><Badge variant={SEV_VARIANT[f.severity] || "default"}>{f.severity}</Badge></td>
                      <td>
                        <Badge variant={src.variant}>{src.label}</Badge>
                        <div className="rx-muted rx-mono" style={{ fontSize: 11 }}>{f.source_tool}</div>
                      </td>
                      <td><Badge>{f.status.replace("_", " ")}</Badge></td>
                      <td className="rx-mono">{f.occurrence_count}</td>
                      <td className="rx-muted">{new Date(f.last_detected_at).toLocaleDateString()}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selected && (
        <div className="rx-modal-backdrop" role="dialog" aria-modal="true">
          <div className="rx-modal rx-modal-lg">
            <div className="rx-modal-header">
              <div>
                <div className="rx-row" style={{ gap: 8 }}>
                  <Badge variant={SEV_VARIANT[selected.severity] || "default"}>{selected.severity}</Badge>
                  <Badge variant={SOURCE_BADGE[selected.source_type]?.variant || "default"}>
                    {SOURCE_BADGE[selected.source_type]?.label || selected.source_type}
                  </Badge>
                </div>
                <h3 className="rx-h3" style={{ margin: "6px 0 0" }}>{selected.title}</h3>
              </div>
              <button type="button" className="rx-icon-btn" aria-label="Close" onClick={() => setSelected(null)}>
                <X size={16} />
              </button>
            </div>
            <div className="rx-modal-body" style={{ maxHeight: 520, overflowY: "auto" }}>
              <div className="rx-row" style={{ gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
                <span className="rx-mono-chip">{selected.repository_name}</span>
                <span className="rx-mono-chip">
                  {selected.file_path || "file"}
                  {selected.location_verified && selected.line_number ? `:${selected.line_number}` : ""}
                </span>
                <span className="rx-mono-chip">{selected.source_tool}</span>
              </div>

              <p style={{ marginTop: 0, color: "var(--rx-text)" }}>{selected.description}</p>

              {selected.evidence && (
                <div style={{ marginBottom: 12 }}>
                  <div className="rx-label" style={{ marginBottom: 4 }}>Evidence</div>
                  <pre className="rx-diff-code" style={{ padding: 10, backgroundColor: "var(--rx-bg)", border: "1px solid var(--rx-border)", borderRadius: 6, overflowX: "auto" }}>
                    {selected.evidence}
                  </pre>
                </div>
              )}

              {selected.recommended_fix && (
                <div style={{ marginBottom: 14 }}>
                  <div className="rx-label" style={{ marginBottom: 4 }}>Recommended Fix</div>
                  <p className="rx-muted" style={{ margin: 0 }}>{selected.recommended_fix}</p>
                </div>
              )}

              {canEdit && (
                <form onSubmit={handleUpdate} style={{ padding: 12, border: "1px solid var(--rx-border)", borderRadius: 8, backgroundColor: "var(--rx-bg)", marginBottom: 14 }}>
                  <div className="rx-grid-2">
                    <div className="rx-field" style={{ marginBottom: 8 }}>
                      <label className="rx-label" htmlFor="finding-status">Status</label>
                      <select id="finding-status" className="rx-select" value={nextStatus} onChange={(e) => setNextStatus(e.target.value)}>
                        <option value="open">Open</option>
                        <option value="in_progress">In Progress</option>
                        <option value="resolved">Resolved</option>
                        <option value="ignored">Ignored</option>
                      </select>
                    </div>
                    <div className="rx-field" style={{ marginBottom: 8 }}>
                      <label className="rx-label" htmlFor="finding-reason">Reason {nextStatus === "ignored" ? "(required)" : "(optional)"}</label>
                      <input
                        id="finding-reason"
                        className="rx-input"
                        required={nextStatus === "ignored"}
                        placeholder="Context for status change..."
                        value={statusReason}
                        onChange={(e) => setStatusReason(e.target.value)}
                      />
                    </div>
                  </div>
                  <Button type="submit" size="sm" disabled={saving}>{saving ? "Updating..." : "Update Finding"}</Button>
                </form>
              )}

              <div className="rx-label" style={{ marginBottom: 6 }}>
                Occurrence History ({selected.occurrences?.length || 0})
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                {(selected.occurrences || []).slice(0, 8).map((occ) => (
                  <div key={occ.id} className="rx-row-between" style={{ fontSize: 12, padding: "6px 8px", border: "1px solid var(--rx-border)", borderRadius: 6 }}>
                    <span className="rx-mono">
                      {occ.pull_request_number ? `PR #${occ.pull_request_number}` : "Run"} · {occ.commit_sha?.slice(0, 7) || "—"} · line {occ.line_number ?? "—"}
                    </span>
                    <span className="rx-muted">{new Date(occ.detected_at).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
