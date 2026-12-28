import React, { useEffect, useState } from "react";
import { Navigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { AuthLayout } from "../layouts/AuthLayout";
import { API_BASE, api } from "../services/api";

const ERROR_MESSAGES = {
  github_not_configured:
    "GitHub OAuth is not configured yet. Add GITHUB_OAUTH_CLIENT_ID and GITHUB_OAUTH_CLIENT_SECRET in backend/.env.",
  google_not_configured:
    "Google OAuth is not configured yet. Add GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET in backend/.env.",
  oauth_state_mismatch:
    "Sign-in session verification failed or expired. Please try again.",
  oauth_failed:
    "Authentication provider could not complete sign-in. Please verify credentials and try again.",
  email_unverified:
    "A verified email address on your GitHub or Google account is required to sign in.",
};

function GoogleLogo({ size = 28 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.49 12.27c0-.79-.07-1.54-.19-2.27H12v4.51h6.47c-.29 1.48-1.14 2.73-2.4 3.58v3h3.86c2.26-2.09 3.56-5.17 3.56-8.82z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.86-3c-1.08.72-2.45 1.16-4.07 1.16-3.13 0-5.78-2.11-6.73-4.96H1.29v3.09C3.26 21.3 7.31 24 12 24z"
      />
      <path
        fill="#FBBC05"
        d="M5.27 14.29c-.25-.72-.38-1.49-.38-2.29s.14-1.57.38-2.29V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.98-3.09z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.98 3.09c.95-2.85 3.6-4.96 6.73-4.96z"
      />
    </svg>
  );
}

function GitHubLogo({ size = 28 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="#181612" aria-hidden="true">
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M12 0C5.37 0 0 5.37 0 12c0 5.31 3.435 9.795 8.205 11.385.6.105.825-.255.825-.57 0-.285-.015-1.23-.015-2.235-3.015.555-3.795-.735-4.035-1.41-.135-.345-.72-1.41-1.23-1.695-.42-.225-1.02-.78-.015-.795.945-.015 1.62.87 1.845 1.23 1.08 1.815 2.805 1.305 3.495.99.105-.78.42-1.305.765-1.605-2.67-.3-5.46-1.335-5.46-5.925 0-1.305.465-2.385 1.23-3.225-.12-.3-.54-1.53.12-3.18 0 0 1.005-.315 3.3 1.23.96-.27 1.98-.405 3-.405s2.04.135 3 .405c2.295-1.56 3.3-1.23 3.3-1.23.66 1.65.24 2.88.12 3.18.765.84 1.23 1.905 1.23 3.225 0 4.605-2.805 5.625-5.475 5.925.435.375.81 1.095.81 2.22 0 1.605-.015 2.895-.015 3.3 0 .315.225.69.825.57A12.02 12.02 0 0024 12c0-6.63-5.37-12-12-12z"
      />
    </svg>
  );
}

export function LoginPage() {
  const { user, organizations, loading } = useAuth();
  const [searchParams] = useSearchParams();
  const [providers, setProviders] = useState(null);

  const errorCode = searchParams.get("error") || "";
  const errorMessage = ERROR_MESSAGES[errorCode] || "";

  useEffect(() => {
    api
      .get("/auth/oauth/providers/")
      .then((res) => setProviders(res))
      .catch(() => setProviders(null));
  }, []);

  if (!loading && user) {
    return (
      <Navigate
        to={organizations.length ? `/o/${organizations[0].slug}/dashboard` : "/onboarding"}
        replace
      />
    );
  }

  const handleOAuthLogin = (provider) => {
    window.location.href = `${API_BASE}/auth/oauth/${provider}/login/`;
  };

  return (
    <AuthLayout
      title="Sign in to ReviewX"
      subtitle="Continue securely using your GitHub or Google account."
    >
      {errorMessage && (
        <div className="rx-alert rx-alert-error" role="alert">
          {errorMessage}
        </div>
      )}

      <div className="rx-oauth-row">
        <button
          type="button"
          className="rx-oauth-symbol-btn"
          aria-label="Sign in with GitHub"
          title="Sign in with GitHub"
          onClick={() => handleOAuthLogin("github")}
        >
          <GitHubLogo size={30} />
        </button>

        <button
          type="button"
          className="rx-oauth-symbol-btn"
          aria-label="Sign in with Google"
          title="Sign in with Google"
          onClick={() => handleOAuthLogin("google")}
        >
          <GoogleLogo size={28} />
        </button>
      </div>

      {providers && (!providers.github?.configured || !providers.google?.configured) ? (
        <p className="rx-oauth-hint">
          OAuth credentials are configured via backend <code>.env</code> (
          {!providers.github?.configured ? "GitHub pending" : "GitHub ready"} ·{" "}
          {!providers.google?.configured ? "Google pending" : "Google ready"}).
        </p>
      ) : (
        <p className="rx-oauth-hint">
          GitHub &amp; Google SSO only · HttpOnly session cookies
        </p>
      )}
    </AuthLayout>
  );
}
