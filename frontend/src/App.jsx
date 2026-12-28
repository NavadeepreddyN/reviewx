import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";
import { useAuth } from "./hooks/useAuth";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { CodeQualityPage } from "./pages/CodeQualityPage";
import { CustomRulesPage } from "./pages/CustomRulesPage";
import { DashboardPage } from "./pages/DashboardPage";
import { FindingsPage } from "./pages/FindingsPage";
import { IntegrationsPage } from "./pages/IntegrationsPage";
import { LoginPage } from "./pages/LoginPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { PullRequestDetailPage } from "./pages/PullRequestDetailPage";
import { PullRequestsPage } from "./pages/PullRequestsPage";
import { RepositoriesPage } from "./pages/RepositoriesPage";
import { RepositoryDetailPage } from "./pages/RepositoryDetailPage";
import { SecurityPage } from "./pages/SecurityPage";
import { SettingsPage } from "./pages/SettingsPage";

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--rx-text-muted)" }}>
        Loading ReviewX...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function RootRedirect() {
  const { user, organizations, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  if (organizations.length === 0) return <Navigate to="/onboarding" replace />;
  return <Navigate to={`/o/${organizations[0].slug}/dashboard`} replace />;
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<RootRedirect />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<Navigate to="/login" replace />} />
            <Route path="/forgot-password" element={<Navigate to="/login" replace />} />
            <Route path="/reset-password" element={<Navigate to="/login" replace />} />

            <Route
              path="/onboarding"
              element={
                <ProtectedRoute>
                  <OnboardingPage />
                </ProtectedRoute>
              }
            />

            <Route path="/o/:orgSlug/dashboard" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/repositories" element={<ProtectedRoute><RepositoriesPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/repositories/:repoId" element={<ProtectedRoute><RepositoryDetailPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/pull-requests" element={<ProtectedRoute><PullRequestsPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/repositories/:repoId/pulls/:prNumber" element={<ProtectedRoute><PullRequestDetailPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/findings" element={<ProtectedRoute><FindingsPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/quality" element={<ProtectedRoute><CodeQualityPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/security" element={<ProtectedRoute><SecurityPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/analytics" element={<ProtectedRoute><AnalyticsPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/rules" element={<ProtectedRoute><CustomRulesPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/integrations" element={<ProtectedRoute><IntegrationsPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/notifications" element={<ProtectedRoute><NotificationsPage /></ProtectedRoute>} />
            <Route path="/o/:orgSlug/settings" element={<ProtectedRoute><SettingsPage /></ProtectedRoute>} />

            <Route path="*" element={<RootRedirect />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  );
}
