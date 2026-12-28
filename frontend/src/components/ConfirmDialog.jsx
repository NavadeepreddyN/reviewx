import React from "react";
import { X } from "lucide-react";
import { Button } from "./Button";

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  variant = "danger",
  loading = false,
  onConfirm,
  onCancel,
}) {
  if (!open) return null;

  return (
    <div className="rx-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="rx-confirm-title">
      <div className="rx-modal">
        <div className="rx-modal-header">
          <h3 id="rx-confirm-title" className="rx-h3" style={{ margin: 0 }}>
            {title}
          </h3>
          <button type="button" className="rx-icon-btn" aria-label="Close dialog" onClick={onCancel}>
            <X size={16} />
          </button>
        </div>
        <div className="rx-modal-body">{description}</div>
        <div className="rx-modal-footer">
          <Button variant="secondary" size="sm" onClick={onCancel} disabled={loading}>
            {cancelLabel}
          </Button>
          <Button variant={variant} size="sm" onClick={onConfirm} disabled={loading}>
            {loading ? "Working..." : confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
