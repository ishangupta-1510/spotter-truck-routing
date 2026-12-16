"""Risk grid over the trip corridor for every hour from now to +48 h.

The whole 49-hour cube is returned in one response so the browser's time
slider never has to go back to the server. Rows are spaced evenly in Web
Mercator (not in latitude) so the grid drops straight onto a Leaflet image
overlay with each cell where it belongs.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any

from . import weather
from .geo import inverse_mercator_y, mercator_y
from .risk import assess

HOURS = 49  # 0..48 inclusive
# One forecast location per cell. About 300 cells is two batched Open-Meteo requests
# and stays well inside the free tier's per-minute budget (each location counts as a call).
MAX_CELLS = 300
MIN_SIDE_CELLS = 6
MAX_SIDE_CELLS = 40
PAD_FRACTION = 0.12
MIN_PAD_DEG = 0.3
UNKNOWN = -1


def grid_shape(south: float, west: float, north: float, east: float) -> tuple[int, int]:
    """(rows, cols) with at most MAX_CELLS cells that look roughly square on a Web Mercator map."""
    width = math.radians(east - west)
    height = mercator_y(north) - mercator_y(south)
    aspect = width / height
    cols = math.floor(math.sqrt(MAX_CELLS * aspect))
    rows = math.floor(math.sqrt(MAX_CELLS / aspect))
    return _clamp(rows), _clamp(cols)


def _clamp(n: int) -> int:
    return max(MIN_SIDE_CELLS, min(MAX_SIDE_CELLS, n))


def padded(south: float, west: float, north: float, east: float) -> tuple[float, ...]:
    pad_lat = max((north - south) * PAD_FRACTION, MIN_PAD_DEG)
    pad_lon = max((east - west) * PAD_FRACTION, MIN_PAD_DEG)
    return (
        max(south - pad_lat, -84.0),
        west - pad_lon,
        min(north + pad_lat, 84.0),
        east + pad_lon,
    )


def build(
    south: float, west: float, north: float, east: float, load_lb: float,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    south, west, north, east = padded(south, west, north, east)
    rows, cols = grid_shape(south, west, north, east)

    y_s, y_n = mercator_y(south), mercator_y(north)
    # Row 0 is the northern edge, matching image rows top to bottom.
    lat_centers = [inverse_mercator_y(y_n - (r + 0.5) * (y_n - y_s) / rows) for r in range(rows)]
    lon_centers = [west + (c + 0.5) * (east - west) / cols for c in range(cols)]
    points = [(lat, lon) for lat in lat_centers for lon in lon_centers]

    start = weather.floor_hour(now)
    end = start + weather.HOUR * (HOURS - 1)
    series = weather.get_series(points, start, end, now)

    levels: list[list[int]] = []
    gust: list[list[float | None]] = []
    rain: list[list[float | None]] = []
    snow: list[list[float | None]] = []
    for s in series:
        lv, g, r, sn = [], [], [], []
        for h in range(HOURS):
            wx = s.at(start + weather.HOUR * h) if s else None
            if wx is None:
                lv.append(UNKNOWN)
                g.append(None)
                r.append(None)
                sn.append(None)
                continue
            lv.append(int(assess(wx.effective_wind_mph, wx.rain_in_hr, wx.snow_in_hr, load_lb).level))
            g.append(round(wx.effective_wind_mph, 1))
            r.append(round(wx.rain_in_hr, 3))
            sn.append(round(wx.snow_in_hr, 3))
        levels.append(lv)
        gust.append(g)
        rain.append(r)
        snow.append(sn)

    return {
        "bounds": {"south": south, "west": west, "north": north, "east": east},
        "rows": rows,
        "cols": cols,
        "start": start.isoformat().replace("+00:00", "Z"),
        "hours": HOURS,
        "load_lb": load_lb,
        # Cell-major (row by row from the north-west corner), then hour.
        "levels": levels,
        "wind_mph": gust,
        "rain_in_hr": rain,
        "snow_in_hr": snow,
    }
