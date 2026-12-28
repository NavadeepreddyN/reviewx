import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Shield, Trash2, UserPlus } from "lucide-react";
import { AppShell } from "../layouts/AppShell";
import { Badge, RoleBadge } from "../components/Badge";
import { Button } from "../components/Button";
import { EmptyState } from "../components/EmptyState";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";

const ROLES = [
  { value: "owner", label: "Owner" },
  { value: "admin", label: "Admin" },
  { value: "developer", label: "Developer" },
  { value: "reviewer", label: "Reviewer" },
  { value: "readonly", label: "Read-only Member" },
];

export function SettingsPage() {
  const { orgSlug } = useParams();
  const { user, organizations, updateUser, reloadOrganizations } = useAuth();
  const activeOrg = organizations.find((o) => o.slug === orgSlug);
  const canAdmin = activeOrg && ["owner", "admin"].includes(activeOrg.my_role);

  const [tab, setTab] = useState("profile");
  const [feedback, setFeedback] = useState({ type: "", text: "" });

  // Profile state
  const [profile, setProfile] = useState({
    full_name: user?.full_name || "",
    job_title: user?.job_title || "",
    github_username: user?.github_username || "",
  });

  // Org state
  const [orgForm, setOrgForm] = useState({
    name: activeOrg?.name || "",
    description: activeOrg?.description || "",
  });

  // Members / invites / audit
  const [members, setMembers] = useState([]);
  const [invites, setInvites] = useState([]);
  const [auditEvents, setAuditEvents] = useState([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("developer");

  useEffect(() => {
    if (activeOrg) {
      setOrgForm({ name: activeOrg.name || "", description: activeOrg.description || "" });
    }
  }, [activeOrg]);

  const loadMembers = useCallback(async () => {
    try {
      const data = await api.get(`/orgs/${orgSlug}/members/`);
      setMembers(data.results || []);
      if (canAdmin) {
        const inv = await api.get(`/orgs/${orgSlug}/invitations/`);
        setInvites(inv.results || []);
      }
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  }, [orgSlug, canAdmin]);

  const loadAudit = useCallback(async () => {
    if (!canAdmin) return;
    try {
      const data = await api.get(`/orgs/${orgSlug}/audit-events/`);
      setAuditEvents(data.results || []);
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  }, [orgSlug, canAdmin]);

  useEffect(() => {
    setFeedback({ type: "", text: "" });
    if (tab === "members") loadMembers();
    if (tab === "audit") loadAudit();
  }, [tab, loadMembers, loadAudit]);

  const saveProfile = async (e) => {
    e.preventDefault();
    setFeedback({ type: "", text: "" });
    try {
      const data = await api.patch("/auth/me/", profile);
      updateUser(data.user);
      setFeedback({ type: "success", text: "Profile updated." });
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const saveOrg = async (e) => {
    e.preventDefault();
    setFeedback({ type: "", text: "" });
    try {
      await api.patch(`/orgs/${orgSlug}/`, orgForm);
      await reloadOrganizations();
      setFeedback({ type: "success", text: "Organization updated." });
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const sendInvite = async (e) => {
    e.preventDefault();
    setFeedback({ type: "", text: "" });
    try {
      await api.post(`/orgs/${orgSlug}/invitations/`, { email: inviteEmail, role: inviteRole });
      setInviteEmail("");
      setFeedback({ type: "success", text: "Invitation created (check Django console email in development)." });
      loadMembers();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const changeRole = async (memberId, role) => {
    setFeedback({ type: "", text: "" });
    try {
      await api.patch(`/orgs/${orgSlug}/members/${memberId}/`, { role });
      setFeedback({ type: "success", text: "Member role updated." });
      loadMembers();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const removeMember = async (memberId) => {
    setFeedback({ type: "", text: "" });
    try {
      await api.delete(`/orgs/${orgSlug}/members/${memberId}/`);
      loadMembers();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  return (
    <AppShell title="Settings">
      <div className="rx-page-header">
        <div>
          <h1 className="rx-h1">Workspace Settings</h1>
          <p className="rx-subtitle">Manage your profile, organization access control, invitations, and audit trail.</p>
        </div>
      </div>

      <div className="rx-tabs" role="tablist">
        {[
          { id: "profile", label: "Profile" },
          { id: "organization", label: "Organization" },
          { id: "members", label: "Members & Roles" },
          ...(canAdmin ? [{ id: "audit", label: "Audit Log" }] : []),
        ].map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            className={`rx-tab ${tab === item.id ? "is-active" : ""}`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {feedback.text && (
        <div className={`rx-alert ${feedback.type === "error" ? "rx-alert-error" : "rx-alert-success"}`}>
          {feedback.text}
        </div>
      )}

      {tab === "profile" && (
        <section className="rx-card" style={{ maxWidth: 600 }}>
          <div className="rx-card-header">
            <h2 className="rx-h3">User Profile</h2>
            <Badge>{user?.email}</Badge>
          </div>
          <form className="rx-card-body" onSubmit={saveProfile}>
            <div className="rx-field">
              <label className="rx-label" htmlFor="p-name">Full name</label>
              <input
                id="p-name"
                className="rx-input"
                value={profile.full_name}
                onChange={(e) => setProfile((p) => ({ ...p, full_name: e.target.value }))}
              />
            </div>
            <div className="rx-field">
              <label className="rx-label" htmlFor="p-title">Job title</label>
              <input
                id="p-title"
                className="rx-input"
                value={profile.job_title}
                onChange={(e) => setProfile((p) => ({ ...p, job_title: e.target.value }))}
              />
            </div>
            <div className="rx-field">
              <label className="rx-label" htmlFor="p-gh">GitHub username</label>
              <input
                id="p-gh"
                className="rx-input rx-mono"
                value={profile.github_username}
                onChange={(e) => setProfile((p) => ({ ...p, github_username: e.target.value }))}
                placeholder="octocat"
              />
            </div>
            <Button type="submit">Save changes</Button>
          </form>
        </section>
      )}

      {tab === "organization" && (
        <section className="rx-card" style={{ maxWidth: 600 }}>
          <div className="rx-card-header">
            <h2 className="rx-h3">Organization Details</h2>
            <Badge className="rx-mono">{orgSlug}</Badge>
          </div>
          <form className="rx-card-body" onSubmit={saveOrg}>
            <div className="rx-field">
              <label className="rx-label" htmlFor="o-name">Organization name</label>
              <input
                id="o-name"
                className="rx-input"
                disabled={!canAdmin}
                value={orgForm.name}
                onChange={(e) => setOrgForm((p) => ({ ...p, name: e.target.value }))}
              />
            </div>
            <div className="rx-field">
              <label className="rx-label" htmlFor="o-desc">Description</label>
              <textarea
                id="o-desc"
                className="rx-textarea"
                disabled={!canAdmin}
                value={orgForm.description}
                onChange={(e) => setOrgForm((p) => ({ ...p, description: e.target.value }))}
              />
            </div>
            {canAdmin ? (
              <Button type="submit">Save organization</Button>
            ) : (
              <p className="rx-muted" style={{ margin: 0 }}>Only Admins and Owners can update organization settings.</p>
            )}
          </form>
        </section>
      )}

      {tab === "members" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {canAdmin && (
            <section className="rx-card">
              <div className="rx-card-header">
                <h2 className="rx-h3">Invite Member</h2>
              </div>
              <form className="rx-card-body" onSubmit={sendInvite} style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
                <div className="rx-field" style={{ flex: "1 1 260px", marginBottom: 0 }}>
                  <label className="rx-label" htmlFor="inv-email">Email address</label>
                  <input
                    id="inv-email"
                    className="rx-input"
                    type="email"
                    required
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    placeholder="engineer@company.com"
                  />
                </div>
                <div className="rx-field" style={{ flex: "0 1 200px", marginBottom: 0 }}>
                  <label className="rx-label" htmlFor="inv-role">Role</label>
                  <select id="inv-role" className="rx-select" value={inviteRole} onChange={(e) => setInviteRole(e.target.value)}>
                    {ROLES.map((r) => (
                      <option key={r.value} value={r.value}>{r.label}</option>
                    ))}
                  </select>
                </div>
                <Button type="submit">
                  <UserPlus size={15} />
                  Send invite
                </Button>
              </form>
            </section>
          )}

          <section className="rx-card">
            <div className="rx-card-header">
              <h2 className="rx-h3">Members ({members.length})</h2>
            </div>
            <div className="rx-table-wrap">
              <table className="rx-table">
                <thead>
                  <tr>
                    <th>Member</th>
                    <th>Email</th>
                    <th>Role</th>
                    {canAdmin && <th style={{ width: 80 }}>Actions</th>}
                  </tr>
                </thead>
                <tbody>
                  {members.map((m) => (
                    <tr key={m.id}>
                      <td style={{ fontWeight: 500, color: "var(--rx-text)" }}>{m.user.full_name}</td>
                      <td className="rx-mono" style={{ fontSize: 12.5 }}>{m.user.email}</td>
                      <td>
                        {canAdmin ? (
                          <select
                            className="rx-select"
                            style={{ width: 170, height: 32 }}
                            value={m.role}
                            onChange={(e) => changeRole(m.id, e.target.value)}
                          >
                            {ROLES.map((r) => (
                              <option key={r.value} value={r.value}>{r.label}</option>
                            ))}
                          </select>
                        ) : (
                          <RoleBadge role={m.role} />
                        )}
                      </td>
                      {canAdmin && (
                        <td>
                          <button
                            type="button"
                            className="rx-icon-btn"
                            title="Remove member"
                            onClick={() => removeMember(m.id)}
                          >
                            <Trash2 size={15} />
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {canAdmin && invites.length > 0 && (
            <section className="rx-card">
              <div className="rx-card-header">
                <h2 className="rx-h3">Invitations</h2>
              </div>
              <div className="rx-table-wrap">
                <table className="rx-table">
                  <thead>
                    <tr>
                      <th>Email</th>
                      <th>Role</th>
                      <th>Status</th>
                      <th>Invited By</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invites.map((inv) => (
                      <tr key={inv.id}>
                        <td className="rx-mono" style={{ fontSize: 12.5 }}>{inv.email}</td>
                        <td><RoleBadge role={inv.role} /></td>
                        <td><Badge tone={inv.status === "accepted" ? "success" : inv.status === "pending" ? "low" : "neutral"}>{inv.status}</Badge></td>
                        <td>{inv.invited_by_email}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      )}

      {tab === "audit" && canAdmin && (
        <section className="rx-card">
          <div className="rx-card-header">
            <h2 className="rx-h3">Immutable Audit Log</h2>
          </div>
          {auditEvents.length === 0 ? (
            <EmptyState icon={Shield} title="No audit events yet" description="Security and administrative events will appear here automatically." />
          ) : (
            <div className="rx-table-wrap">
              <table className="rx-table">
                <thead>
                  <tr>
                    <th>Timestamp</th>
                    <th>Action</th>
                    <th>Actor</th>
                    <th>Target</th>
                    <th>IP Address</th>
                  </tr>
                </thead>
                <tbody>
                  {auditEvents.map((ev) => (
                    <tr key={ev.id}>
                      <td className="rx-mono" style={{ fontSize: 12 }}>{new Date(ev.created_at).toLocaleString()}</td>
                      <td className="rx-mono" style={{ fontSize: 12.5, color: "var(--rx-navy)" }}>{ev.action}</td>
                      <td>{ev.actor_email || ev.actor_type}</td>
                      <td className="rx-mono" style={{ fontSize: 12 }}>{ev.target_type || "—"}</td>
                      <td className="rx-mono" style={{ fontSize: 12 }}>{ev.ip_address || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </AppShell>
  );
}
