import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AuthLayout } from "../layouts/AuthLayout";
import { Button } from "../components/Button";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";

export function OnboardingPage() {
  const navigate = useNavigate();
  const { reloadOrganizations } = useAuth();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const org = await api.post("/orgs/", { name, description });
      await reloadOrganizations();
      navigate(`/o/${org.slug}/dashboard`);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      title="Create your organization"
      subtitle="Organizations isolate repositories, pull requests, findings, custom rules, and audit history."
    >
      {error && <div className="rx-alert rx-alert-error">{error}</div>}
      <form onSubmit={handleSubmit}>
        <div className="rx-field">
          <label className="rx-label" htmlFor="org-name">Organization name</label>
          <input
            id="org-name"
            className="rx-input"
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Acme Engineering"
          />
        </div>
        <div className="rx-field">
          <label className="rx-label" htmlFor="org-desc">Description (optional)</label>
          <textarea
            id="org-desc"
            className="rx-textarea"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Core platform & API services"
          />
        </div>
        <Button type="submit" block disabled={submitting}>
          {submitting ? "Creating organization..." : "Create organization"}
        </Button>
      </form>
    </AuthLayout>
  );
}
