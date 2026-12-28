import React from "react";
import logoUrl from "../assets/reviewx-logo.png";

/**
 * ReviewX official emblem mark.
 * Uses the tightly trimmed transparent PNG asset so the interlocking geometry stays crisp at all sizes.
 */
export function BrandMark({ size = 28, alt = "ReviewX logo" }) {
  return (
    <img
      src={logoUrl}
      width={size}
      height={size}
      alt={alt}
      draggable={false}
      style={{
        width: size,
        height: size,
        objectFit: "contain",
        display: "block",
        flexShrink: 0,
        userSelect: "none",
      }}
    />
  );
}

export function BrandWordmark({ size = 28, textSize = 15.5 }) {
  return (
    <span className="rx-row" style={{ gap: 10 }}>
      <BrandMark size={size} alt="" />
      <span
        style={{
          fontWeight: 700,
          fontSize: textSize,
          letterSpacing: "-0.025em",
          color: "var(--rx-text)",
          lineHeight: 1,
        }}
      >
        Review<span style={{ color: "var(--rx-accent)" }}>X</span>
      </span>
    </span>
  );
}
