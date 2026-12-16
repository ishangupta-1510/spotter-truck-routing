import { memo } from "react";
import type { RouteOption } from "../api/types";
import { formatDateTime, formatDuration, formatMiles } from "../lib/format";
import { levelColor, levelLabel } from "../lib/risk";
import { RiskBar } from "./RiskBar";

interface Props {
  route: RouteOption;
  color: string;
  selected: boolean;
  onSelect: (id: string) => void;
}

export const RouteCard = memo(function RouteCard({ route, color, selected, onSelect }: Props) {
  const rests = [
    route.breaks ? `${route.breaks} x 30 min break` : "",
    route.resets ? `${route.resets} x 10 h reset` : "",
  ].filter(Boolean);

  return (
    <button
      type="button"
      className={`route-card${selected ? " selected" : ""}${route.recommended ? " recommended" : ""}`}
      onClick={() => onSelect(route.id)}
      aria-pressed={selected}
    >
      <div className="route-card__head">
        <span className="route-card__swatch" style={{ background: color }} />
        <strong>{route.name}</strong>
        <span className="route-card__rank">#{route.rank}</span>
        {route.recommended && <span className="badge">Recommended</span>}
      </div>
      {route.via && <div className="route-card__via">via {route.via}</div>}
      <dl className="route-card__stats">
        <div>
          <dt>Distance</dt>
          <dd>{formatMiles(route.distance_mi)}</dd>
        </div>
        <div>
          <dt>Driving</dt>
          <dd>{formatDuration(route.driving_s)}</dd>
        </div>
        <div>
          <dt>Trip time</dt>
          <dd title={rests.join(", ") || "No rest stops needed"}>{formatDuration(route.trip_s)}</dd>
        </div>
        <div>
          <dt>Arrives</dt>
          <dd>{formatDateTime(route.arrival)}</dd>
        </div>
      </dl>
      <RiskBar risk={route.risk} />
      <div className="route-card__foot">
        <span>
          Worst:{" "}
          <b style={{ color: levelColor(route.risk.max_level) }}>{levelLabel(route.risk.max_level)}</b>
        </span>
        <span>Avg risk {route.risk.avg_risk === null ? "n/a" : route.risk.avg_risk.toFixed(2)}</span>
        {rests.length > 0 && <span>{rests.join(", ")}</span>}
      </div>
    </button>
  );
});
