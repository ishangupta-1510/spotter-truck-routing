"""Hourly forecasts from Open-Meteo, batched and cached.

Units requested: wind in mph, precipitation in inches. Open-Meteo reports `rain`
and `snowfall` as the total over the preceding hour, so the value stamped 14:00
is the rate (in/hr) for 13:00-14:00. `snowfall` is snow depth (not water
equivalent) and is converted to inches by `precipitation_unit=inch`.
`wind_gusts_10m` is the maximum gust over the preceding hour.

A time t therefore reads the hour stamped ceil(t): the hour window that contains t.

Points are snapped to a 0.1 degree grid (about 7 miles), which is close to the
resolution of the forecast models and lets nearby checkpoints and overlapping
routes share one forecast. Each cached series is reused for 20 minutes.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Sequence

from django.conf import settings
from django.core.cache import cache

from .geo import LatLon
from .http import UpstreamError, get_json

HOURLY_VARS = ("wind_speed_10m", "wind_gusts_10m", "rain", "snowfall")
GRID_DEG = 0.1
FORECAST_DAYS = 16  # Open-Meteo's maximum
MIN_WINDOW_H = 48  # always fetch at least the heatmap's range so it can share the cache
CACHE_TTL_S = 20 * 60
CHUNK = 200  # locations per request (keeps the URL around 5 KB)
WORKERS = 3

HOUR = timedelta(hours=1)


def floor_hour(t: datetime) -> datetime:
    return t.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def ceil_hour(t: datetime) -> datetime:
    f = floor_hour(t)
    return f if f == t.astimezone(UTC) else f + HOUR


def forecast_horizon(now: datetime) -> datetime:
    """Last hour Open-Meteo forecasts (its days are counted in UTC from today)."""
    today = floor_hour(now).replace(hour=0)
    return today + timedelta(days=FORECAST_DAYS) - HOUR


def snap(point: LatLon) -> LatLon:
    return (round(point[0] / GRID_DEG) * GRID_DEG, round(point[1] / GRID_DEG) * GRID_DEG)


@dataclass(frozen=True)
class HourlyWeather:
    time: datetime
    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float

    @property
    def effective_wind_mph(self) -> float:
        """The wind the risk rules use: the gust, or the sustained wind if that is higher.

        Gusts are what push a high-sided trailer over, and the hourly maximum
        gust is always at least the sustained wind, so in practice this is the gust.
        """
        return max(self.wind_mph, self.gust_mph)


@dataclass
class Series:
    start: datetime  # UTC, on the hour
    wind: list[float | None]
    gust: list[float | None]
    rain: list[float | None]
    snow: list[float | None]

    @property
    def end(self) -> datetime:
        return self.start + HOUR * (len(self.wind) - 1)

    def covers(self, first: datetime, last: datetime) -> bool:
        return self.start <= first and self.end >= last

    def index_for(self, t: datetime) -> int | None:
        i = int((ceil_hour(t) - self.start) / HOUR)
        return i if 0 <= i < len(self.wind) else None

    def at(self, t: datetime) -> HourlyWeather | None:
        i = self.index_for(t)
        return None if i is None else self.at_index(i)

    def at_index(self, i: int) -> HourlyWeather | None:
        wind, gust = self.wind[i], self.gust[i]
        if wind is None and gust is None:
            return None
        return HourlyWeather(
            time=self.start + HOUR * i,
            wind_mph=float(wind if wind is not None else gust),
            gust_mph=float(gust if gust is not None else wind),
            rain_in_hr=float(self.rain[i] or 0.0),
            snow_in_hr=float(self.snow[i] or 0.0),
        )


def _cache_key(p: LatLon) -> str:
    return f"wx:{p[0]:.1f}:{p[1]:.1f}"


def _parse(item: dict[str, Any]) -> Series:
    hourly = item["hourly"]
    start = datetime.fromisoformat(hourly["time"][0]).replace(tzinfo=UTC)
    return Series(
        start=start,
        wind=hourly["wind_speed_10m"],
        gust=hourly["wind_gusts_10m"],
        rain=hourly["rain"],
        snow=hourly["snowfall"],
    )


def _fetch(points: Sequence[LatLon], first: datetime, last: datetime) -> list[Series]:
    params = {
        "latitude": ",".join(f"{p[0]:.1f}" for p in points),
        "longitude": ",".join(f"{p[1]:.1f}" for p in points),
        "hourly": ",".join(HOURLY_VARS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
        "start_hour": first.strftime("%Y-%m-%dT%H:%M"),
        "end_hour": last.strftime("%Y-%m-%dT%H:%M"),
    }
    body = get_json(
        "Open-Meteo weather", f"{settings.OPEN_METEO_BASE_URL}/v1/forecast", params, timeout=30
    )
    items = body if isinstance(body, list) else [body]
    if len(items) != len(points):
        raise UpstreamError("Open-Meteo weather", "response does not match the requested points")
    return [_parse(item) for item in items]


def get_series(
    points: Sequence[LatLon], first: datetime, last: datetime, now: datetime | None = None
) -> list[Series | None]:
    """Forecast series covering [first, last] (clipped to the forecast range) for each point.

    Returns None for a point only when the whole window lies outside the forecast range.
    """
    now = now or datetime.now(UTC)
    window_first = max(floor_hour(first), floor_hour(now))
    window_last = min(
        max(ceil_hour(last), floor_hour(now) + HOUR * MIN_WINDOW_H), forecast_horizon(now)
    )
    if window_first > window_last:
        return [None] * len(points)

    snapped = [snap(p) for p in points]
    found: dict[LatLon, Series] = {}
    missing: list[LatLon] = []
    for p in dict.fromkeys(snapped):
        hit = cache.get(_cache_key(p))
        if hit is not None and hit.covers(window_first, min(ceil_hour(last), window_last)):
            found[p] = hit
        else:
            missing.append(p)

    chunks = [missing[i : i + CHUNK] for i in range(0, len(missing), CHUNK)]
    if chunks:
        with ThreadPoolExecutor(max_workers=min(WORKERS, len(chunks))) as pool:
            results = list(pool.map(lambda c: _fetch(c, window_first, window_last), chunks))
        for chunk, series_list in zip(chunks, results):
            for p, series in zip(chunk, series_list):
                found[p] = series
                cache.set(_cache_key(p), series, CACHE_TTL_S)
    return [found[p] for p in snapped]


def is_beyond_forecast(t: datetime, now: datetime) -> bool:
    return ceil_hour(t) > forecast_horizon(now)
