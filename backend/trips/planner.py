"""Trip planning: routes -> checkpoints -> forecasts -> risk -> recommendation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from . import hos, routing, weather
from .geo import bbox, simplify
from .geocoding import Place
from .recommend import RouteRisk, explain, rank, summarize
from .risk import LEVEL_LABELS, RiskLevel, assess
from .sampling import Checkpoint, sample_route

# About 30 m: invisible at trip zoom levels, cuts the geometry sent to the browser ~10x.
DISPLAY_TOLERANCE_DEG = 0.0003
ROUTE_NAMES = "ABC"


@dataclass(frozen=True)
class TripRequest:
    origin: Place
    destination: Place
    departure: datetime
    load_lb: float
    interval_mi: int
    apply_hos: bool = True


def _iso(t: datetime) -> str:
    return t.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _checkpoint_json(cp: Checkpoint, wx: weather.HourlyWeather | None, load_lb: float) -> dict:
    out: dict[str, Any] = {
        "index": cp.index,
        "mile": round(cp.mile, 1),
        "lat": round(cp.point[0], 5),
        "lon": round(cp.point[1], 5),
        "eta": _iso(cp.eta),
        "driving_s": round(cp.driving_s),
        "segment_mi": round(cp.segment_mi, 2),
        "weather": None,
        "level": None,
        "reasons": ["No forecast available this far ahead"],
    }
    if wx is not None:
        result = assess(wx.effective_wind_mph, wx.rain_in_hr, wx.snow_in_hr, load_lb)
        out["weather"] = {
            "time": _iso(wx.time),
            "wind_mph": round(wx.wind_mph, 1),
            "gust_mph": round(wx.gust_mph, 1),
            "rain_in_hr": round(wx.rain_in_hr, 3),
            "snow_in_hr": round(wx.snow_in_hr, 3),
        }
        out["level"] = int(result.level)
        out["reasons"] = result.reasons
    return out


def _risk_json(risk: RouteRisk) -> dict:
    return {
        "miles_by_level": {LEVEL_LABELS[lvl]: round(m, 1) for lvl, m in risk.miles_by_level.items()},
        "unknown_miles": round(risk.unknown_miles, 1),
        "avg_risk": None if risk.avg_risk is None else round(risk.avg_risk, 3),
        "max_level": None if risk.max_level is None else int(risk.max_level),
    }


def plan_trip(req: TripRequest, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    routes, warnings = routing.get_routes(
        (req.origin.lat, req.origin.lon), (req.destination.lat, req.destination.lon)
    )

    sampled = [
        sample_route(
            r.points, r.segment_miles, r.segment_seconds, req.interval_mi, req.departure,
            req.apply_hos,
        )
        for r in routes
    ]
    all_cps = [cp for cps in sampled for cp in cps]
    last_eta = max(cp.eta for cp in all_cps)
    series = weather.get_series([cp.point for cp in all_cps], req.departure, last_eta, now)
    series_by_cp = dict(zip((id(cp) for cp in all_cps), series))

    route_json: list[dict[str, Any]] = []
    options: list[tuple[RouteRisk, float]] = []
    for name, route, cps in zip(ROUTE_NAMES, routes, sampled):
        cp_json = []
        for cp in cps:
            s = series_by_cp[id(cp)]
            cp_json.append(_checkpoint_json(cp, s.at(cp.eta) if s else None, req.load_lb))
        risk = summarize(
            [
                (cp.segment_mi, None if j["level"] is None else RiskLevel(j["level"]))
                for cp, j in zip(cps, cp_json)
            ]
        )
        trip_s = hos.elapsed_seconds(route.driving_s, req.apply_hos)
        breaks, resets = hos.rest_counts(route.driving_s) if req.apply_hos else (0, 0)
        options.append((risk, trip_s))
        route_json.append(
            {
                "id": name,
                "name": f"Route {name}",
                "via": route.via,
                "source": route.source,
                "distance_mi": round(route.distance_mi, 1),
                "driving_s": round(route.driving_s),
                "trip_s": round(trip_s),
                "arrival": _iso(cps[-1].eta),
                "breaks": breaks,
                "resets": resets,
                "geometry": [
                    [round(lat, 5), round(lon, 5)]
                    for lat, lon in simplify(route.points, DISPLAY_TOLERANCE_DEG)
                ],
                "checkpoints": cp_json,
                "risk": _risk_json(risk),
            }
        )

    order = rank(options)
    best = order[0]
    for position, i in enumerate(order, start=1):
        route_json[i]["rank"] = position
        route_json[i]["recommended"] = position == 1
    reason = explain([(route_json[i]["name"], *options[i]) for i in order])

    unknown = sum(r["risk"]["unknown_miles"] for r in route_json)
    if unknown > 0:
        warnings.append(
            "Part of the trip is past the forecast range "
            f"(through {_iso(weather.forecast_horizon(now))}); those miles show as unknown "
            "and are left out of the risk averages."
        )

    south, west, north, east = bbox([r.points for r in routes])
    return {
        "generated_at": _iso(now),
        "departure": _iso(req.departure),
        "origin": req.origin.as_dict(),
        "destination": req.destination.as_dict(),
        "load_lb": req.load_lb,
        "interval_mi": req.interval_mi,
        "apply_hos": req.apply_hos,
        "routes": route_json,
        "recommended_id": route_json[best]["id"],
        "recommendation": reason,
        "bbox": {"south": south, "west": west, "north": north, "east": east},
        "warnings": warnings,
    }
