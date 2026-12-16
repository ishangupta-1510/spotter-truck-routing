import { useEffect, useState } from "react";
import type { HeatmapResponse } from "../api/types";
import { hourTime } from "../lib/heatmap";
import { formatDateTime } from "../lib/format";

interface Props {
  data: HeatmapResponse | null;
  loading: boolean;
  error: string | null;
  enabled: boolean;
  onToggle: (enabled: boolean) => void;
  hour: number;
  onHour: (hour: number) => void;
  departure: string | null;
}

const PLAY_STEP_MS = 450;

export function HeatmapControl({ data, loading, error, enabled, onToggle, hour, onHour, departure }: Props) {
  const [playing, setPlaying] = useState(false);
  const maxHour = (data?.hours ?? 49) - 1;

  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => onHour(hour >= maxHour ? 0 : hour + 1), PLAY_STEP_MS);
    return () => window.clearInterval(id);
  }, [playing, hour, maxHour, onHour]);

  const departureHour =
    data && departure
      ? Math.round((new Date(departure).getTime() - new Date(data.start).getTime()) / 3_600_000)
      : null;
  const departureInRange = departureHour !== null && departureHour >= 0 && departureHour <= maxHour;

  return (
    <div className="heat-control map-panel">
      <label className="checkbox">
        <input type="checkbox" checked={enabled} onChange={(e) => onToggle(e.target.checked)} />
        Weather heatmap
      </label>
      {loading && <span className="muted">Loading corridor forecast...</span>}
      {error && <span className="error-text">{error}</span>}
      {data && enabled && (
        <>
          <button
            type="button"
            className="icon-button"
            onClick={() => setPlaying((p) => !p)}
            aria-label={playing ? "Pause" : "Play"}
          >
            {playing ? "❚❚" : "▶"}
          </button>
          <div className="heat-control__slider">
            <input
              type="range"
              min={0}
              max={maxHour}
              step={1}
              value={hour}
              onChange={(e) => {
                setPlaying(false);
                onHour(Number(e.target.value));
              }}
              aria-label="Forecast hour"
              list="heat-ticks"
            />
            <datalist id="heat-ticks">
              {[0, 12, 24, 36, 48].map((h) => (
                <option key={h} value={h} />
              ))}
            </datalist>
            {departureInRange && (
              <button
                type="button"
                className="heat-control__depart"
                style={{ left: `${(departureHour / maxHour) * 100}%` }}
                onClick={() => onHour(departureHour)}
                title="Jump to departure time"
              >
                Depart
              </button>
            )}
          </div>
          <span className="heat-control__time">
            <b>+{hour} h</b> {formatDateTime(hourTime(data, hour).toISOString())}
          </span>
        </>
      )}
    </div>
  );
}
