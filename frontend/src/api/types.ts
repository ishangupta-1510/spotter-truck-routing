/** Shapes returned by the Django API (see backend/trips/planner.py and heatmap.py). */

export type LevelIndex = 0 | 1 | 2 | 3 | 4;

export interface Place {
  label: string;
  lat: number;
  lon: number;
}

/** A picked suggestion, or free text the server geocodes. */
export type PlaceInput = Place | string;

export interface CheckpointWeather {
  time: string;
  wind_mph: number;
  gust_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
}

export interface Checkpoint {
  index: number;
  mile: number;
  lat: number;
  lon: number;
  eta: string;
  driving_s: number;
  segment_mi: number;
  weather: CheckpointWeather | null;
  level: LevelIndex | null;
  reasons: string[];
}

export interface RouteRisk {
  miles_by_level: Record<string, number>;
  unknown_miles: number;
  avg_risk: number | null;
  max_level: LevelIndex | null;
}

export interface RouteOption {
  id: string;
  name: string;
  via: string;
  source: "osrm" | "detour";
  distance_mi: number;
  driving_s: number;
  trip_s: number;
  arrival: string;
  breaks: number;
  resets: number;
  geometry: [number, number][];
  checkpoints: Checkpoint[];
  risk: RouteRisk;
  rank: number;
  recommended: boolean;
}

export interface Bounds {
  south: number;
  west: number;
  north: number;
  east: number;
}

export interface PlanResponse {
  generated_at: string;
  departure: string;
  origin: Place;
  destination: Place;
  load_lb: number;
  interval_mi: number;
  apply_hos: boolean;
  routes: RouteOption[];
  recommended_id: string;
  recommendation: string;
  bbox: Bounds;
  warnings: string[];
}

export interface PlanRequest {
  origin: PlaceInput;
  destination: PlaceInput;
  departure: string;
  load_lb: number;
  interval_mi: 10 | 25 | 50;
  apply_hos: boolean;
}

export interface HeatmapResponse {
  bounds: Bounds;
  rows: number;
  cols: number;
  start: string;
  hours: number;
  load_lb: number;
  /** One entry per cell, row by row from the north-west corner; each holds one value per hour. -1 = no data. */
  levels: number[][];
  wind_mph: (number | null)[][];
  rain_in_hr: (number | null)[][];
  snow_in_hr: (number | null)[][];
}
