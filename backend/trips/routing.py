"""Route options from OSRM, adjusted for a truck, always three distinct ones when possible.

OSRM's `alternatives` often returns one or two routes. The rest are built by
routing through a via point pushed sideways from the midpoint of the trip, on
either side, then dropping candidates that mostly retrace a route we already have.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.core.cache import cache

from .geo import METERS_PER_MILE, LatLon, haversine_mi, offset_point, overlap_fraction
from .http import Throttle, UpstreamError, get_json

log = logging.getLogger(__name__)

ROUTE_COUNT = 3

# Truck travel time. OSRM's public server only has a car profile, so each segment's
# car speed is scaled down and capped at a typical truck governor speed.
TRUCK_SPEED_RATIO = 0.90
TRUCK_MAX_SPEED_MPH = 65.0

# Via-point detours, as a share of the straight-line trip length, tried in order.
# Positive is left of the direction of travel, negative is right.
DETOUR_OFFSETS = (0.12, -0.12, 0.25, -0.25, 0.4, -0.4)
# A candidate is a new option only if at most this share of it retraces an existing route.
MAX_OVERLAP = 0.85
# Fallback when nothing that distinct exists (e.g. a single highway corridor).
MAX_OVERLAP_FALLBACK = 0.97
# Detours longer than this multiple of the fastest route are not worth offering.
MAX_DETOUR_RATIO = 1.6

CACHE_TTL_S = 30 * 60

# OSRM's demo server asks for at most one request per second.
_throttle = Throttle(1.0)


class NoRouteError(Exception):
    pass


@dataclass
class Route:
    points: list[LatLon]
    segment_miles: list[float]
    segment_seconds: list[float]  # truck-adjusted
    car_seconds: float
    via: str  # human-readable roads, e.g. "I 80, I 76"
    source: str  # "osrm" or "detour"

    @property
    def distance_mi(self) -> float:
        return sum(self.segment_miles)

    @property
    def driving_s(self) -> float:
        return sum(self.segment_seconds)


def truck_seconds(meters: float, car_seconds: float) -> float:
    miles = meters / METERS_PER_MILE
    if miles <= 0:
        return max(car_seconds, 0.0)
    if car_seconds <= 0:
        return miles / TRUCK_MAX_SPEED_MPH * 3600
    car_mph = miles / (car_seconds / 3600)
    truck_mph = min(car_mph * TRUCK_SPEED_RATIO, TRUCK_MAX_SPEED_MPH)
    return miles / truck_mph * 3600


def parse_osrm_route(data: dict[str, Any], source: str) -> Route:
    coords = data["geometry"]["coordinates"]
    points = [(lat, lon) for lon, lat in coords]
    meters: list[float] = []
    seconds: list[float] = []
    for leg in data["legs"]:
        ann = leg.get("annotation") or {}
        meters += ann.get("distance", [])
        seconds += ann.get("duration", [])
    if len(meters) != len(points) - 1 or len(seconds) != len(meters):
        # No usable annotations: spread the total duration over the geometry by distance.
        meters = [haversine_mi(a, b) * METERS_PER_MILE for a, b in zip(points, points[1:])]
        total_m = sum(meters) or 1.0
        seconds = [data["duration"] * m / total_m for m in meters]
    roads = []
    for leg in data["legs"]:
        for name in (leg.get("summary") or "").split(", "):
            if name and name not in roads:
                roads.append(name)
    return Route(
        points=points,
        segment_miles=[m / METERS_PER_MILE for m in meters],
        segment_seconds=[truck_seconds(m, s) for m, s in zip(meters, seconds)],
        car_seconds=float(data["duration"]),
        via=", ".join(roads[:3]),
        source=source,
    )


def _osrm(waypoints: list[LatLon], alternatives: bool) -> list[dict[str, Any]]:
    coord_str = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in waypoints)
    key = f"osrm:{coord_str}:{alternatives}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    _throttle.wait()
    params = {
        "overview": "full",
        "geometries": "geojson",
        "steps": "true",  # needed for the per-leg road summary
        "annotations": "distance,duration",
        "alternatives": str(ROUTE_COUNT) if alternatives else "false",
    }
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{coord_str}"
    try:
        body = get_json("OSRM routing", url, params, timeout=30)
    except UpstreamError as exc:
        if isinstance(exc.body, dict) and exc.body.get("code") in {"NoRoute", "NoSegment"}:
            raise NoRouteError(exc.body.get("message") or "No route found") from None
        raise
    if body.get("code") != "Ok":
        if body.get("code") in {"NoRoute", "NoSegment"}:
            raise NoRouteError(body.get("message") or "No route found")
        raise UpstreamError("OSRM routing", body.get("message") or str(body.get("code")))
    routes = body["routes"]
    for r in routes:
        for leg in r["legs"]:
            leg.pop("steps", None)  # large and unused once the summary is read
    cache.set(key, routes, CACHE_TTL_S)
    return routes


def is_distinct(candidate: Route, existing: list[Route], max_overlap: float) -> bool:
    return all(
        overlap_fraction(r.points, candidate.points) <= max_overlap
        and overlap_fraction(candidate.points, r.points) <= max_overlap
        for r in existing
    )


def get_routes(origin: LatLon, destination: LatLon) -> tuple[list[Route], list[str]]:
    """Up to three distinct truck routes, fastest first, plus any warnings."""
    warnings: list[str] = []
    routes: list[Route] = []
    for data in _osrm([origin, destination], alternatives=True):
        route = parse_osrm_route(data, "osrm")
        if not routes or is_distinct(route, routes, MAX_OVERLAP):
            routes.append(route)
    routes = routes[:ROUTE_COUNT]

    rejected: list[Route] = []
    if len(routes) < ROUTE_COUNT and haversine_mi(origin, destination) > 5:
        fastest_mi = min(r.distance_mi for r in routes)
        for offset in DETOUR_OFFSETS:
            if len(routes) >= ROUTE_COUNT:
                break
            via = offset_point(origin, destination, offset)
            try:
                data = _osrm([origin, via, destination], alternatives=False)[0]
            except (NoRouteError, UpstreamError) as exc:
                log.info("detour via %s skipped: %s", via, exc)
                continue
            candidate = parse_osrm_route(data, "detour")
            if candidate.distance_mi > fastest_mi * MAX_DETOUR_RATIO:
                continue
            if is_distinct(candidate, routes, MAX_OVERLAP):
                routes.append(candidate)
            else:
                rejected.append(candidate)
        for candidate in rejected:
            if len(routes) >= ROUTE_COUNT:
                break
            if is_distinct(candidate, routes, MAX_OVERLAP_FALLBACK):
                routes.append(candidate)

    if len(routes) < ROUTE_COUNT:
        warnings.append(
            f"Only {len(routes)} distinct route(s) exist between these points; "
            "showing what was found."
        )
    routes.sort(key=lambda r: r.driving_s)
    return routes, warnings
