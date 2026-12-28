import React, { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AuthLayout } from "../layouts/AuthLayout";
import { Button } from "../components/Button";
import { api } from "../services/api";

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [password, setPassword] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await api.post("/auth/password-reset/confirm/", { token, new_password: password });
      setDone(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      title="Set a new password"
      subtitle="Choose a strong password of at least 10 characters."
      footer={<Link to="/login" className="rx-muted">Back to sign in</Link>}
    >
      {!token && <div className="rx-alert rx-alert-error">Reset token is missing from the URL.</div>}
      {error && <div className="rx-alert rx-alert-error">{error}</div>}
      {done ? (
        <div className="rx-alert rx-alert-success">
          Your password has been updated. You can now <Link to="/login">sign in</Link>.
        </div>
      ) : (
        <form onSubmit={handleSubmit}>
          <div className="rx-field">
            <label className="rx-label" htmlFor="rp-password">New password</label>
            <input
              id="rp-password"
              className="rx-input"
              type="password"
              minLength={10}
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <Button type="submit" block disabled={!token || submitting}>
            {submitting ? "Updating..." : "Update password"}
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
