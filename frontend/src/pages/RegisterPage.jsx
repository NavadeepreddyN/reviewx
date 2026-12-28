import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AuthLayout } from "../layouts/AuthLayout";
import { Button } from "../components/Button";
import { useAuth } from "../hooks/useAuth";

export function RegisterPage() {
  const navigate = useNavigate();
  const { register } = useAuth();
  const [form, setForm] = useState({ full_name: "", email: "", job_title: "", password: "" });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const update = (field) => (e) => setForm((prev) => ({ ...prev, [field]: e.target.value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await register(form);
      navigate("/onboarding");
    } catch (err) {
      setError(err.message || "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      title="Create your ReviewX account"
      subtitle="Start with a private engineering organization and connect repositories."
      footer={
        <span className="rx-muted">
          Already have an account? <Link to="/login">Sign in</Link>
        </span>
      }
    >
      {error && <div className="rx-alert rx-alert-error" role="alert">{error}</div>}
      <form onSubmit={handleSubmit}>
        <div className="rx-field">
          <label className="rx-label" htmlFor="reg-name">Full name</label>
          <input
            id="reg-name"
            className="rx-input"
            type="text"
            required
            value={form.full_name}
            onChange={update("full_name")}
            placeholder="Alex Rivera"
          />
        </div>
        <div className="rx-field">
          <label className="rx-label" htmlFor="reg-email">Work email</label>
          <input
            id="reg-email"
            className="rx-input"
            type="email"
            required
            value={form.email}
            onChange={update("email")}
            placeholder="alex@company.com"
          />
        </div>
        <div className="rx-field">
          <label className="rx-label" htmlFor="reg-title">Role (optional)</label>
          <input
            id="reg-title"
            className="rx-input"
            type="text"
            value={form.job_title}
            onChange={update("job_title")}
            placeholder="Staff Software Engineer"
          />
        </div>
        <div className="rx-field">
          <label className="rx-label" htmlFor="reg-password">Password (min 10 characters)</label>
          <input
            id="reg-password"
            className="rx-input"
            type="password"
            minLength={10}
            required
            value={form.password}
            onChange={update("password")}
            placeholder="Use a strong passphrase"
          />
        </div>
        <Button type="submit" block disabled={submitting}>
          {submitting ? "Creating account..." : "Create account"}
        </Button>
      </form>
    </AuthLayout>
  );
}
