import React from "react";

export function Badge({ children, tone = "neutral", className = "" }) {
  const toneClass = tone === "neutral" ? "" : `rx-badge-${tone}`;
  return <span className={`rx-badge ${toneClass} ${className}`.trim()}>{children}</span>;
}

export function RoleBadge({ role }) {
  const map = {
    owner: "indigo",
    admin: "teal",
    developer: "low",
    reviewer: "medium",
    readonly: "neutral",
  };
  const label = {
    owner: "Owner",
    admin: "Admin",
    developer: "Developer",
    reviewer: "Reviewer",
    readonly: "Read-only",
  };
  return <Badge tone={map[role] || "neutral"}>{label[role] || role}</Badge>;
}
