import { memo } from "react";
import type { RouteRisk } from "../api/types";
import { formatMiles } from "../lib/format";
import { LEVELS, UNKNOWN_COLOR } from "../lib/risk";

/** Stacked bar of miles per risk level, plus the non-zero counts underneath. */
export const RiskBar = memo(function RiskBar({ risk }: { risk: RouteRisk }) {
  const parts = [
    ...LEVELS.map((l) => ({ label: l.label, color: l.color, miles: risk.miles_by_level[l.label] ?? 0 })),
    { label: "No forecast", color: UNKNOWN_COLOR, miles: risk.unknown_miles },
  ].filter((p) => p.miles > 0);
  const total = parts.reduce((sum, p) => sum + p.miles, 0) || 1;

  return (
    <div className="risk-bar">
      <div className="risk-bar__track" role="img" aria-label="Miles per risk level">
        {parts.map((p) => (
          <span
            key={p.label}
            style={{ width: `${(p.miles / total) * 100}%`, background: p.color }}
            title={`${p.label}: ${formatMiles(p.miles)}`}
          />
        ))}
      </div>
      <ul className="risk-bar__legend">
        {parts.map((p) => (
          <li key={p.label}>
            <i style={{ background: p.color }} />
            {p.label} {formatMiles(p.miles)}
          </li>
        ))}
      </ul>
    </div>
  );
});
