import React from "react";

export function StatCard({ label, value, meta }) {
  return (
    <div className="rx-stat-card">
      <div className="rx-stat-label">{label}</div>
      <div className="rx-stat-value">{value}</div>
      {meta && <div className="rx-stat-meta">{meta}</div>}
    </div>
  );
}
