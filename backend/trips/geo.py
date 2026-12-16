"""Small geometry helpers. Coordinates are (lat, lon) tuples in degrees."""

from __future__ import annotations

import math
from bisect import bisect_right
from typing import Sequence

LatLon = tuple[float, float]

EARTH_RADIUS_MI = 3958.7613
METERS_PER_MILE = 1609.344


def haversine_mi(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(h)))


def cumulative(values: Sequence[float]) -> list[float]:
    """[v0, v1, ...] -> [0, v0, v0+v1, ...] (one longer than the input)."""
    out = [0.0]
    for v in values:
        out.append(out[-1] + v)
    return out


def interpolate_along(
    points: Sequence[LatLon], cum: Sequence[float], target: float
) -> tuple[LatLon, int, float]:
    """Point at distance `target` along a polyline whose cumulative distances are `cum`.

    Returns the point, the index of the segment it falls in and the fraction
    into that segment, so callers can interpolate other per-vertex values.
    """
    if target <= 0:
        return points[0], 0, 0.0
    if target >= cum[-1]:
        return points[-1], len(points) - 2, 1.0
    i = bisect_right(cum, target) - 1
    seg = cum[i + 1] - cum[i]
    frac = 0.0 if seg == 0 else (target - cum[i]) / seg
    (la, lo), (lb, lob) = points[i], points[i + 1]
    return (la + (lb - la) * frac, lo + (lob - lo) * frac), i, frac


def offset_point(origin: LatLon, dest: LatLon, fraction: float) -> LatLon:
    """Midpoint of origin->dest pushed sideways by `fraction` of the straight-line length.

    Positive fractions go left of the direction of travel, negative go right.
    Works in a local equirectangular frame, which is plenty for picking a via point.
    """
    mid_lat = (origin[0] + dest[0]) / 2
    mid_lon = (origin[1] + dest[1]) / 2
    k = math.cos(math.radians(mid_lat))
    dx = (dest[1] - origin[1]) * k
    dy = dest[0] - origin[0]
    # Left-hand perpendicular of (dx, dy) is (-dy, dx).
    return (mid_lat + dx * fraction, mid_lon + (-dy * fraction) / max(k, 1e-6))


def simplify(points: Sequence[LatLon], tolerance_deg: float) -> list[LatLon]:
    """Ramer-Douglas-Peucker (iterative). Keeps the first and last point."""
    n = len(points)
    if n < 3:
        return list(points)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tolerance_deg * tolerance_deg
    while stack:
        start, end = stack.pop()
        ax, ay = points[start][1], points[start][0]
        bx, by = points[end][1], points[end][0]
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        best, best_d2 = -1, tol2
        for i in range(start + 1, end):
            px, py = points[i][1], points[i][0]
            if seg2 == 0:
                d2 = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
                d2 = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d2 > best_d2:
                best, best_d2 = i, d2
        if best != -1:
            keep[best] = True
            stack.append((start, best))
            stack.append((best, end))
    return [p for p, k in zip(points, keep) if k]


def overlap_fraction(a: Sequence[LatLon], b: Sequence[LatLon], cell_deg: float = 0.02) -> float:
    """Share of polyline `b`'s length that runs within roughly one grid cell of polyline `a`.

    Both lines are densified to ~1 mile steps and bucketed into a lat/lon grid;
    a `b` sample counts as shared when its cell or a neighbouring cell holds an `a` sample.
    """
    def densify(line: Sequence[LatLon]) -> list[LatLon]:
        out: list[LatLon] = [line[0]]
        for p, q in zip(line, line[1:]):
            steps = max(1, int(haversine_mi(p, q)))
            for s in range(1, steps + 1):
                f = s / steps
                out.append((p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f))
        return out

    def cell(p: LatLon) -> tuple[int, int]:
        return (math.floor(p[0] / cell_deg), math.floor(p[1] / cell_deg))

    cells_a = {cell(p) for p in densify(a)}
    samples_b = densify(b)
    shared = 0
    for p in samples_b:
        cy, cx = cell(p)
        if any((cy + dy, cx + dx) in cells_a for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
            shared += 1
    return shared / len(samples_b)


def bbox(lines: Sequence[Sequence[LatLon]]) -> tuple[float, float, float, float]:
    """(south, west, north, east) covering every point of every line."""
    lats = [p[0] for line in lines for p in line]
    lons = [p[1] for line in lines for p in line]
    return min(lats), min(lons), max(lats), max(lons)


def mercator_y(lat: float) -> float:
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def inverse_mercator_y(y: float) -> float:
    return math.degrees(2 * math.atan(math.exp(y)) - math.pi / 2)
