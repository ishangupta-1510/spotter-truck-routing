import { LEVELS, UNKNOWN_COLOR } from "../lib/risk";

export function Legend() {
  return (
    <div className="legend map-panel">
      <strong>Risk level</strong>
      <ul>
        {LEVELS.map((l) => (
          <li key={l.label}>
            <i style={{ background: l.color }} />
            {l.label}
          </li>
        ))}
        <li>
          <i style={{ background: UNKNOWN_COLOR }} />
          No forecast
        </li>
      </ul>
      <small>Wind = gust (or sustained if higher)</small>
    </div>
  );
}
