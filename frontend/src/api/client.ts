import type { Bounds, HeatmapResponse, Place, PlanRequest, PlanResponse } from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly fields?: Record<string, string[]>,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError("Cannot reach the server. Is the backend running?");
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const fields = body?.fields as Record<string, string[]> | undefined;
    const detail = fields
      ? Object.entries(fields)
          .map(([k, v]) => `${k.replace("_", " ")}: ${[v].flat().join(" ")}`)
          .join("; ")
      : "";
    throw new ApiError(
      [body?.error ?? `Request failed (HTTP ${res.status})`, detail].filter(Boolean).join(" "),
      fields,
    );
  }
  return body as T;
}

export function geocode(query: string, signal?: AbortSignal): Promise<{ results: Place[] }> {
  return request(`/api/geocode?q=${encodeURIComponent(query)}`, { signal });
}

export function planTrip(req: PlanRequest, signal?: AbortSignal): Promise<PlanResponse> {
  return request("/api/plan", { method: "POST", body: JSON.stringify(req), signal });
}

export function fetchHeatmap(
  bounds: Bounds,
  loadLb: number,
  signal?: AbortSignal,
): Promise<HeatmapResponse> {
  const q = new URLSearchParams({
    south: String(bounds.south),
    west: String(bounds.west),
    north: String(bounds.north),
    east: String(bounds.east),
    load_lb: String(loadLb),
  });
  return request(`/api/heatmap?${q}`, { signal });
}
