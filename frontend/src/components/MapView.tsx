import type { LatLngBoundsExpression } from "leaflet";
import { useEffect } from "react";
import { MapContainer, TileLayer, useMap } from "react-leaflet";
import type { Checkpoint, HeatmapResponse, RouteOption } from "../api/types";
import { CheckpointPopup } from "./CheckpointPopup";
import { HeatmapLayer } from "./HeatmapLayer";
import { CheckpointMarkers, RouteLines } from "./RouteLayers";

export interface FitTarget {
  bounds: LatLngBoundsExpression;
  key: number;
}

export interface PickedCheckpoint {
  routeId: string;
  checkpoint: Checkpoint;
}

interface Props {
  routes: RouteOption[];
  markerRoutes: RouteOption[];
  colors: Record<string, string>;
  selectedId: string | null;
  onSelectRoute: (id: string) => void;
  picked: PickedCheckpoint | null;
  onPick: (routeId: string, checkpoint: Checkpoint) => void;
  onClosePick: () => void;
  fit: FitTarget | null;
  heatmap: HeatmapResponse | null;
  hour: number;
}

function FitBounds({ fit }: { fit: FitTarget | null }) {
  const map = useMap();
  useEffect(() => {
    if (fit) map.fitBounds(fit.bounds, { padding: [40, 40], maxZoom: 12 });
    // Refit only when a new target is requested, not when the same bounds re-render.
  }, [map, fit?.key]);
  return null;
}

const US_CENTER: [number, number] = [39.5, -98.35];

export function MapView(props: Props) {
  const { routes, picked } = props;
  const pickedRoute = picked ? routes.find((r) => r.id === picked.routeId) : undefined;
  return (
    <MapContainer center={US_CENTER} zoom={4} preferCanvas className="map" worldCopyJump>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={18}
      />
      <FitBounds fit={props.fit} />
      {props.heatmap && <HeatmapLayer data={props.heatmap} hour={props.hour} />}
      <RouteLines
        routes={routes}
        colors={props.colors}
        selectedId={props.selectedId}
        onSelect={props.onSelectRoute}
      />
      <CheckpointMarkers routes={props.markerRoutes} onPick={props.onPick} />
      {picked && pickedRoute && (
        <CheckpointPopup
          key={`${picked.routeId}-${picked.checkpoint.index}`}
          routeName={pickedRoute.name}
          checkpoint={picked.checkpoint}
          onClose={props.onClosePick}
        />
      )}
    </MapContainer>
  );
}
