import React from "react";

export function Button({
  children,
  variant = "primary",
  size = "md",
  block = false,
  type = "button",
  className = "",
  ...props
}) {
  const classes = [
    "rx-btn",
    `rx-btn-${variant}`,
    size === "sm" ? "rx-btn-sm" : "",
    block ? "rx-btn-block" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <button type={type} className={classes} {...props}>
      {children}
    </button>
  );
}
