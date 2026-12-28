import React from "react";

/**
 * Restrained enterprise SVG trend line chart using ReviewX palette only.
 * Renders real persisted data points — never synthesizes placeholder series.
 */
export function LineTrendChart({ data = [], color = "#A67C00", height = 180, unit = "" }) {
  if (!data || data.length === 0) return null;

  const width = 560;
  const padX = 36;
  const padY = 20;
  const values = data.map((d) => Number(d.value ?? 0));
  const minVal = Math.min(...values, 0);
  const maxVal = Math.max(...values, minVal + 1);
  const range = maxVal - minVal || 1;
  const innerW = width - padX * 2;
  const innerH = height - padY * 2;

  const points = data.map((d, i) => {
    const x = data.length === 1 ? width / 2 : padX + (i / (data.length - 1)) * innerW;
    const y = padY + innerH - ((Number(d.value ?? 0) - minVal) / range) * innerH;
    return { x, y, label: d.date, val: Number(d.value ?? 0) };
  });

  const pathD = points.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      style={{ width: "100%", height: "auto", display: "block" }}
      role="img"
      aria-label="Trend line chart"
    >
      {[0, 0.5, 1].map((t) => {
        const y = padY + innerH * t;
        const labelVal = (maxVal - range * t).toFixed(0);
        return (
          <g key={t}>
            <line x1={padX} x2={width - padX} y1={y} y2={y} stroke="#E7E3D8" strokeWidth="1" />
            <text x={padX - 6} y={y + 4} fontSize="10" fill="#736B5E" textAnchor="end" fontFamily="JetBrains Mono, monospace">
              {labelVal}
            </text>
          </g>
        );
      })}
      {points.length > 1 && <path d={pathD} fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />}
      {points.map((p, i) => (
        <circle key={i} cx={p.x} cy={p.y} r="3.5" fill="#FFFFFF" stroke={color} strokeWidth="2">
          <title>{`${p.label}: ${p.val}${unit}`}</title>
        </circle>
      ))}
      <text x={padX} y={height - 4} fontSize="10" fill="#667085" fontFamily="JetBrains Mono, monospace">
        {points[0].label}
      </text>
      {points.length > 1 && (
        <text x={width - padX} y={height - 4} fontSize="10" fill="#667085" textAnchor="end" fontFamily="JetBrains Mono, monospace">
          {points[points.length - 1].label}
        </text>
      )}
    </svg>
  );
}

/**
 * Restrained horizontal distribution bar list (no rainbow palette).
 */
export function BarDistribution({ items = [], color = "#A67C00" }) {
  if (!items || items.length === 0) return null;
  const max = Math.max(...items.map((i) => Number(i.count || 0)), 1);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {items.map((item) => {
        const pct = (Number(item.count || 0) / max) * 100;
        return (
          <div key={item.label}>
            <div className="rx-row-between" style={{ fontSize: 12.5, marginBottom: 4 }}>
              <span style={{ color: "var(--rx-text)", fontWeight: 500, textTransform: "capitalize" }}>
                {String(item.label).replace("_", " ")}
              </span>
              <span className="rx-mono" style={{ color: "var(--rx-text-secondary)" }}>
                {item.count}
              </span>
            </div>
            <div style={{ height: 6, borderRadius: 999, backgroundColor: "var(--rx-surface-muted)", overflow: "hidden" }}>
              <div style={{ height: "100%", width: `${pct}%`, backgroundColor: item.color || color, borderRadius: 999 }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}
