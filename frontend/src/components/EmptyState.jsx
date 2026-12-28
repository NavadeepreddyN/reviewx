import React from "react";

export function EmptyState({ icon: Icon, title, description, action = null }) {
  return (
    <div className="rx-empty">
      {Icon && (
        <div className="rx-empty-icon">
          <Icon size={18} strokeWidth={1.75} />
        </div>
      )}
      <h3 className="rx-h3">{title}</h3>
      {description && (
        <p className="rx-muted" style={{ maxWidth: 460, margin: 0 }}>
          {description}
        </p>
      )}
      {action && <div style={{ marginTop: 8 }}>{action}</div>}
    </div>
  );
}
