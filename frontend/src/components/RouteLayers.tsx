import { memo } from "react";
import { CircleMarker, Polyline } from "react-leaflet";
import type { Checkpoint, RouteOption } from "../api/types";
import { levelColor } from "../lib/risk";

interface RoutesProps {
  routes: RouteOption[];
  colors: Record<string, string>;
  selectedId: string | null;
  onSelect: (id: string) => void;
}

/** Route lines; the selected one is drawn last (on top) and thicker, with a white casing. */
export const RouteLines = memo(function RouteLines({ routes, colors, selectedId, onSelect }: RoutesProps) {
  const ordered = [...routes].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId));
  return (
    <>
      {ordered.map((route) => {
        const selected = route.id === selectedId;
        const color = colors[route.id] ?? "#333";
        return (
          <RouteLine key={route.id} route={route} color={color} selected={selected} onSelect={onSelect} />
        );
      })}
    </>
  );
});

const RouteLine = memo(function RouteLine({
  route,
  color,
  selected,
  onSelect,
}: {
  route: RouteOption;
  color: string;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  const handlers = { click: () => onSelect(route.id) };
  return (
    <>
      {selected && (
        <Polyline positions={route.geometry} pathOptions={{ color: "#fff", weight: 10, opacity: 0.9 }} interactive={false} />
      )}
      <Polyline
        positions={route.geometry}
        eventHandlers={handlers}
        pathOptions={{
          color,
          weight: selected ? 6 : 4,
          opacity: selected ? 1 : 0.55,
          dashArray: selected ? undefined : "8 8",
        }}
      />
    </>
  );
});

interface CheckpointProps {
  routes: RouteOption[];
  onPick: (routeId: string, checkpoint: Checkpoint) => void;
}

/** Risk-coloured checkpoint dots. One click handler per route keeps re-renders cheap. */
export const CheckpointMarkers = memo(function CheckpointMarkers({ routes, onPick }: CheckpointProps) {
  return (
    <>
      {routes.map((route) =>
        route.checkpoints.map((cp) => (
          <CircleMarker
            key={`${route.id}-${cp.index}`}
            center={[cp.lat, cp.lon]}
            radius={cp.level !== null && cp.level >= 2 ? 7 : 5}
            pathOptions={{ color: "#fff", weight: 1.5, fillColor: levelColor(cp.level), fillOpacity: 1 }}
            eventHandlers={{ click: () => onPick(route.id, cp) }}
          />
        )),
      )}
    </>
  );
});
