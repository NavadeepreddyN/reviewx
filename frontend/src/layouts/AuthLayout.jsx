import React from "react";
import { ShieldCheck, GitPullRequest, Layers } from "lucide-react";
import { BrandMark, BrandWordmark } from "../components/BrandMark";

export function AuthLayout({ title, subtitle, children, footer }) {
  return (
    <div className="rx-auth-layout">
      <aside className="rx-auth-aside">
        <BrandWordmark size={34} textSize={18} />

        <div style={{ maxWidth: 440 }}>
          <h2 className="rx-h1" style={{ fontSize: 28, lineHeight: "36px", marginBottom: 12 }}>
            Automated code review built for engineering rigor.
          </h2>
          <p className="rx-subtitle" style={{ marginBottom: 32 }}>
            Deterministic static analysis, dependency vulnerability intelligence, quality metrics, and structured AI-assisted review across every pull request.
          </p>

          <ul className="rx-feature-list">
            <li className="rx-feature-item">
              <div className="rx-feature-icon">
                <GitPullRequest size={16} strokeWidth={1.75} />
              </div>
              <div>
                <div style={{ fontWeight: 600, fontSize: 13.5, color: "var(--rx-text)" }}>
                  Language-aware PR orchestration
                </div>
                <div className="rx-muted">
                  Selects compatible analyzers per diff revision without blocking HTTP requests.
                </div>
              </div>
            </li>
            <li className="rx-feature-item">
              <div className="rx-feature-icon">
                <ShieldCheck size={16} strokeWidth={1.75} />
              </div>
              <div>
                <div style={{ fontWeight: 600, fontSize: 13.5, color: "var(--rx-text)" }}>
                  Verified provenance &amp; security
                </div>
                <div className="rx-muted">
                  Clearly separates deterministic scanners from advisory AI code suggestions.
                </div>
              </div>
            </li>
            <li className="rx-feature-item">
              <div className="rx-feature-icon">
                <Layers size={16} strokeWidth={1.75} />
              </div>
              <div>
                <div style={{ fontWeight: 600, fontSize: 13.5, color: "var(--rx-text)" }}>
                  Organization isolation &amp; RBAC
                </div>
                <div className="rx-muted">
                  PostgreSQL-backed multi-tenant boundaries with immutable audit history.
                </div>
              </div>
            </li>
          </ul>
        </div>

        <div className="rx-muted" style={{ fontSize: 12 }}>
          ReviewX · React.js · Django REST Framework · PostgreSQL
        </div>
      </aside>

      <main className="rx-auth-panel">
        <div className="rx-auth-card">
          <div style={{ display: "flex", justifyContent: "center", marginBottom: 20 }}>
            <BrandMark size={56} alt="ReviewX" />
          </div>
          <div style={{ marginBottom: 24, textAlign: "center" }}>
            <h1 className="rx-h1">{title}</h1>
            {subtitle && <p className="rx-subtitle">{subtitle}</p>}
          </div>
          {children}
          {footer && <div style={{ marginTop: 20, textAlign: "center" }}>{footer}</div>}
        </div>
      </main>
    </div>
  );
}
