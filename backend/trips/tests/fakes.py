"""Builders for fake OSRM and Open-Meteo payloads."""

from __future__ import annotations

from datetime import datetime, timedelta

from trips.geo import METERS_PER_MILE, haversine_mi


def osrm_route(points, mph=60.0, summary="I 80"):
    """An OSRM route through `points` ((lat, lon) pairs) at a constant car speed."""
    meters = [haversine_mi(a, b) * METERS_PER_MILE for a, b in zip(points, points[1:])]
    seconds = [m / METERS_PER_MILE / mph * 3600 for m in meters]
    return {
        "geometry": {"type": "LineString", "coordinates": [[lon, lat] for lat, lon in points]},
        "legs": [
            {
                "summary": summary,
                "annotation": {"distance": meters, "duration": seconds},
                "steps": [{"big": "payload"}],
            }
        ],
        "distance": sum(meters),
        "duration": sum(seconds),
    }


def line(start, end, n=50):
    return [
        (start[0] + (end[0] - start[0]) * i / n, start[1] + (end[1] - start[1]) * i / n)
        for i in range(n + 1)
    ]


def bent(start, end, bend, n=50):
    """start -> bend -> end."""
    return line(start, bend, n)[:-1] + line(bend, end, n)


def open_meteo(lats, lons, start: datetime, hours: int, gust=10.0, rain=0.0, snow=0.0, wind=5.0):
    times = [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(hours)]

    def series(v):
        return [v(h) if callable(v) else v for h in range(hours)]

    items = [
        {
            "latitude": lat,
            "longitude": lon,
            "hourly": {
                "time": times,
                "wind_speed_10m": series(wind),
                "wind_gusts_10m": series(gust),
                "rain": series(rain),
                "snowfall": series(snow),
            },
        }
        for lat, lon in zip(lats, lons)
    ]
    return items if len(items) > 1 else items[0]
