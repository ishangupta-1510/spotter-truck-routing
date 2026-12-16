import { useCallback, useMemo, useRef, useState } from "react";
import { fetchHeatmap, planTrip } from "./api/client";
import type { Checkpoint, HeatmapResponse, PlanRequest, PlanResponse } from "./api/types";
import { HeatmapControl } from "./components/HeatmapControl";
import { Legend } from "./components/Legend";
import { MapView, type FitTarget, type PickedCheckpoint } from "./components/MapView";
import { RouteCard } from "./components/RouteCard";
import { TripForm } from "./components/TripForm";

const ROUTE_COLORS: Record<string, string> = { A: "#2563eb", B: "#0891b2", C: "#475569" };

function boundsOf(points: [number, number][]): [[number, number], [number, number]] {
  let s = 90, w = 180, n = -90, e = -180;
  for (const [lat, lon] of points) {
    s = Math.min(s, lat);
    n = Math.max(n, lat);
    w = Math.min(w, lon);
    e = Math.max(e, lon);
  }
  return [[s, w], [n, e]];
}

export function App() {
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [allCheckpoints, setAllCheckpoints] = useState(false);
  const [picked, setPicked] = useState<PickedCheckpoint | null>(null);
  const [fit, setFit] = useState<FitTarget | null>(null);

  const [heatmap, setHeatmap] = useState<HeatmapResponse | null>(null);
  const [heatLoading, setHeatLoading] = useState(false);
  const [heatError, setHeatError] = useState<string | null>(null);
  const [heatEnabled, setHeatEnabled] = useState(true);
  const [hour, setHour] = useState(0);

  const requestRef = useRef<AbortController | null>(null);

  const submit = useCallback(async (req: PlanRequest) => {
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    setLoading(true);
    setError(null);
    setPicked(null);
    setHeatmap(null);
    setHeatError(null);
    try {
      const result = await planTrip(req, controller.signal);
      setPlan(result);
      setSelectedId(result.recommended_id);
      const b = result.bbox;
      setFit({ bounds: [[b.south, b.west], [b.north, b.east]], key: Date.now() });

      // The heatmap is fetched after the plan so the routes appear without waiting for it.
      setHeatLoading(true);
      fetchHeatmap(result.bbox, result.load_lb, controller.signal)
        .then((data) => {
          setHeatmap(data);
          const depart = Math.round(
            (new Date(result.departure).getTime() - new Date(data.start).getTime()) / 3_600_000,
          );
          setHour(Math.min(Math.max(depart, 0), data.hours - 1));
        })
        .catch((err: Error) => {
          if (err.name !== "AbortError") setHeatError(err.message);
        })
        .finally(() => {
          if (!controller.signal.aborted) setHeatLoading(false);
        });
    } catch (err) {
      if ((err as Error).name !== "AbortError") setError((err as Error).message);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, []);

  const routes = plan?.routes ?? [];
  const markerRoutes = useMemo(
    () => (allCheckpoints ? routes : routes.filter((r) => r.id === selectedId)),
    [routes, selectedId, allCheckpoints],
  );

  const selectRoute = useCallback((id: string) => {
    setSelectedId(id);
    setPicked((p) => (p && p.routeId !== id ? null : p));
  }, []);

  const focusRoute = useCallback(
    (id: string) => {
      selectRoute(id);
      const route = plan?.routes.find((r) => r.id === id);
      if (route) setFit({ bounds: boundsOf(route.geometry), key: Date.now() });
    },
    [plan, selectRoute],
  );

  const pick = useCallback((routeId: string, checkpoint: Checkpoint) => {
    setPicked({ routeId, checkpoint });
  }, []);
  const closePick = useCallback(() => setPicked(null), []);

  const ordered = useMemo(() => [...routes].sort((a, b) => a.rank - b.rank), [routes]);

  return (
    <div className="layout">
      <aside className="sidebar">
        <header className="sidebar__header">
          <h1>Weather-Aware Truck Routing</h1>
          <p>Three route options, checkpoint forecasts at the truck's ETA, and a load-aware risk ranking.</p>
        </header>
        <TripForm loading={loading} onSubmit={submit} />
        {error && (
          <div className="alert alert--error" role="alert">
            {error}
          </div>
        )}
        {loading && !plan && <div className="skeleton-list" aria-hidden><div /><div /><div /></div>}
        {plan && (
          <section className={`results${loading ? " results--stale" : ""}`} aria-busy={loading}>
            <div className="recommendation">
              <span className="badge">Recommended: Route {plan.recommended_id}</span>
              <p>{plan.recommendation}</p>
            </div>
            {plan.warnings.map((w) => (
              <div key={w} className="alert alert--warn">
                {w}
              </div>
            ))}
            <div className="results__toolbar">
              <span className="muted">
                {plan.load_lb.toLocaleString()} lb &middot; weather every {plan.interval_mi} mi
              </span>
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={allCheckpoints}
                  onChange={(e) => setAllCheckpoints(e.target.checked)}
                />
                Checkpoints for all routes
              </label>
            </div>
            {ordered.map((route) => (
              <RouteCard
                key={route.id}
                route={route}
                color={ROUTE_COLORS[route.id] ?? "#333"}
                selected={route.id === selectedId}
                onSelect={focusRoute}
              />
            ))}
            <p className="footnote">
              Ranked by No Travel miles, then Severe miles, High miles, average risk, and travel time.
              Click a checkpoint on the map for its forecast.
            </p>
          </section>
        )}
      </aside>
      <main className="map-wrap">
        <MapView
          routes={routes}
          markerRoutes={markerRoutes}
          colors={ROUTE_COLORS}
          selectedId={selectedId}
          onSelectRoute={selectRoute}
          picked={picked}
          onPick={pick}
          onClosePick={closePick}
          fit={fit}
          heatmap={heatEnabled ? heatmap : null}
          hour={hour}
        />
        <Legend />
        {plan && (
          <HeatmapControl
            data={heatmap}
            loading={heatLoading}
            error={heatError}
            enabled={heatEnabled}
            onToggle={setHeatEnabled}
            hour={hour}
            onHour={setHour}
            departure={plan.departure}
          />
        )}
        {loading && <div className="map-loading">Fetching routes and forecasts...</div>}
      </main>
    </div>
  );
}
