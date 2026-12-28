import React, { useState } from "react";
import { Link } from "react-router-dom";
import { AuthLayout } from "../layouts/AuthLayout";
import { Button } from "../components/Button";
import { api } from "../services/api";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setStatusMsg("");
    setSubmitting(true);
    try {
      const data = await api.post("/auth/password-reset/request/", { email });
      setStatusMsg(data.message);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      title="Reset your password"
      subtitle="We will send a single-use reset link if an account matches your email."
      footer={<Link to="/login" className="rx-muted">Back to sign in</Link>}
    >
      {error && <div className="rx-alert rx-alert-error">{error}</div>}
      {statusMsg && <div className="rx-alert rx-alert-success">{statusMsg}</div>}
      <form onSubmit={handleSubmit}>
        <div className="rx-field">
          <label className="rx-label" htmlFor="fp-email">Email address</label>
          <input
            id="fp-email"
            className="rx-input"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="name@company.com"
          />
        </div>
        <Button type="submit" block disabled={submitting}>
          {submitting ? "Sending link..." : "Send reset link"}
        </Button>
      </form>
    </AuthLayout>
  );
}
