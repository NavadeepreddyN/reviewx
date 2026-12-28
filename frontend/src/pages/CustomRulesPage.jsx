import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Plus, Sliders, Trash2, X } from "lucide-react";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { EmptyState } from "../components/EmptyState";
import { useToast } from "../context/ToastContext";
import { useAuth } from "../hooks/useAuth";
import { AppShell } from "../layouts/AppShell";
import { api } from "../services/api";

export function CustomRulesPage() {
  const { orgSlug } = useParams();
  const { organizations } = useAuth();
  const toast = useToast();
  const activeOrg = organizations.find((o) => o.slug === orgSlug);
  const canCreate = ["owner", "admin", "developer"].includes(activeOrg?.my_role);
  const isAdmin = ["owner", "admin"].includes(activeOrg?.my_role);

  const [rules, setRules] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);

  const [name, setName] = useState("");
  const [ruleType, setRuleType] = useState("regex");
  const [language, setLanguage] = useState("any");
  const [pattern, setPattern] = useState("");
  const [thresholdValue, setThresholdValue] = useState("");
  const [severity, setSeverity] = useState("medium");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const loadRules = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get(`/orgs/${orgSlug}/rules/`);
      setRules(res.results || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgSlug]);

  useEffect(() => {
    loadRules();
  }, [loadRules]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api.post(`/orgs/${orgSlug}/rules/`, {
        name,
        rule_type: ruleType,
        language,
        pattern: ruleType === "threshold" ? "" : pattern,
        threshold_value: ruleType === "threshold" ? Number(thresholdValue) : null,
        severity,
        description,
        is_enabled: true,
      });
      toast.push("Custom rule created.", "success");
      setName("");
      setPattern("");
      setThresholdValue("");
      setDescription("");
      setShowForm(false);
      await loadRules();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggle = async (rule) => {
    try {
      await api.patch(`/orgs/${orgSlug}/rules/${rule.id}/`, { is_enabled: !rule.is_enabled });
      toast.push(`Rule ${!rule.is_enabled ? "enabled" : "disabled"}.`, "info");
      await loadRules();
    } catch (err) {
      toast.push(err.message, "error");
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await api.delete(`/orgs/${orgSlug}/rules/${deleteTarget.id}/`);
      toast.push("Custom rule deleted.", "success");
      setDeleteTarget(null);
      await loadRules();
    } catch (err) {
      toast.push(err.message, "error");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <AppShell title="Custom Rules">
      <div className="rx-page-header">
        <div>
          <h1 className="rx-h1">Custom Rules</h1>
          <p className="rx-subtitle">
            Organization-level review patterns, forbidden Python imports, and quality thresholds executed during analysis.
          </p>
        </div>
        {canCreate && (
          <Button onClick={() => setShowForm((v) => !v)}>
            <Plus size={15} />
            New Rule
          </Button>
        )}
      </div>

      {error && <div className="rx-alert rx-alert-error">{error}</div>}

      {showForm && canCreate && (
        <section className="rx-card" style={{ marginBottom: 20 }}>
          <div className="rx-card-header">
            <h2 className="rx-h3">Create Custom Rule</h2>
            <button type="button" className="rx-icon-btn" onClick={() => setShowForm(false)} aria-label="Close">
              <X size={16} />
            </button>
          </div>
          <form className="rx-card-body" onSubmit={handleCreate}>
            <div className="rx-grid-2">
              <div className="rx-field">
                <label className="rx-label" htmlFor="rule-name">Rule Name</label>
                <input id="rule-name" className="rx-input" required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Disallow pickle imports" />
              </div>
              <div className="rx-field">
                <label className="rx-label" htmlFor="rule-type">Rule Type</label>
                <select id="rule-type" className="rx-select" value={ruleType} onChange={(e) => setRuleType(e.target.value)}>
                  <option value="regex">Regex Pattern</option>
                  <option value="forbidden_import">Forbidden Import (Python AST)</option>
                  <option value="threshold">Quality Threshold</option>
                </select>
              </div>
              <div className="rx-field">
                <label className="rx-label" htmlFor="rule-lang">Language</label>
                <select id="rule-lang" className="rx-select" value={language} onChange={(e) => setLanguage(e.target.value)}>
                  <option value="any">Any</option>
                  <option value="python">Python</option>
                  <option value="javascript">JavaScript / JSX</option>
                </select>
              </div>
              <div className="rx-field">
                <label className="rx-label" htmlFor="rule-sev">Severity</label>
                <select id="rule-sev" className="rx-select" value={severity} onChange={(e) => setSeverity(e.target.value)}>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                  <option value="info">Info</option>
                </select>
              </div>
            </div>
            {ruleType === "threshold" ? (
              <div className="rx-field">
                <label className="rx-label" htmlFor="rule-thresh">Threshold Value</label>
                <input id="rule-thresh" type="number" step="any" className="rx-input" required value={thresholdValue} onChange={(e) => setThresholdValue(e.target.value)} />
              </div>
            ) : (
              <div className="rx-field">
                <label className="rx-label" htmlFor="rule-pattern">
                  {ruleType === "forbidden_import" ? "Python Module Name" : "Regular Expression"}
                </label>
                <input
                  id="rule-pattern"
                  className="rx-input rx-mono"
                  required
                  placeholder={ruleType === "forbidden_import" ? "e.g., pickle" : "e.g., TODO\\(security\\)"}
                  value={pattern}
                  onChange={(e) => setPattern(e.target.value)}
                />
              </div>
            )}
            <div className="rx-field">
              <label className="rx-label" htmlFor="rule-desc">Description</label>
              <textarea id="rule-desc" className="rx-textarea" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Explain why this policy is enforced..." />
            </div>
            <div className="rx-row" style={{ justifyContent: "flex-end" }}>
              <Button variant="secondary" type="button" onClick={() => setShowForm(false)}>Cancel</Button>
              <Button type="submit" disabled={submitting}>{submitting ? "Creating..." : "Create Rule"}</Button>
            </div>
          </form>
        </section>
      )}

      <section className="rx-card">
        {loading ? (
          <div className="rx-card-body"><span className="rx-skeleton" style={{ height: 100 }} /></div>
        ) : rules.length === 0 ? (
          <EmptyState
            icon={Sliders}
            title="No custom rules configured"
            description="Define organization-specific regex patterns, forbidden Python imports, or quality thresholds to enforce automatically during analysis runs."
            action={canCreate ? <Button onClick={() => setShowForm(true)}>Create First Rule</Button> : null}
          />
        ) : (
          <div className="rx-table-wrap">
            <table className="rx-table">
              <thead>
                <tr>
                  <th>Rule</th>
                  <th>Type</th>
                  <th>Language</th>
                  <th>Target</th>
                  <th>Severity</th>
                  <th>Status</th>
                  <th style={{ textAlign: "right" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rules.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <div style={{ fontWeight: 600, color: "var(--rx-text)" }}>{r.name}</div>
                      <div className="rx-muted rx-mono" style={{ fontSize: 11 }}>{r.slug}</div>
                    </td>
                    <td><Badge>{r.rule_type.replace("_", " ")}</Badge></td>
                    <td>{r.language}</td>
                    <td className="rx-mono" style={{ fontSize: 12 }}>
                      {r.rule_type === "threshold" ? r.threshold_value : r.pattern}
                    </td>
                    <td><Badge>{r.severity}</Badge></td>
                    <td>
                      <Badge variant={r.is_enabled ? "success" : "default"}>
                        {r.is_enabled ? "Enabled" : "Disabled"}
                      </Badge>
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <div className="rx-row" style={{ justifyContent: "flex-end" }}>
                        {canCreate && (
                          <Button variant="secondary" size="sm" onClick={() => handleToggle(r)}>
                            {r.is_enabled ? "Disable" : "Enable"}
                          </Button>
                        )}
                        {isAdmin && (
                          <Button variant="danger" size="sm" onClick={() => setDeleteTarget(r)}>
                            <Trash2 size={13} />
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete custom rule?"
        description={`Deleting "${deleteTarget?.name}" will stop evaluating it in future analysis runs. Existing historical findings remain preserved.`}
        confirmLabel="Delete Rule"
        loading={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
      />
    </AppShell>
  );
}
