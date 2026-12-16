import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
import responses

from trips import weather

from .fakes import open_meteo

NOW = datetime(2026, 12, 16, 10, 20, tzinfo=UTC)
API = re.compile(r"https://api\.open-meteo\.com/v1/forecast.*")


def series(start=datetime(2026, 12, 16, 10, tzinfo=UTC), hours=6):
    return weather.Series(start, [float(h) for h in range(hours)], [h + 10.0 for h in range(hours)],
                          [0.0] * hours, [0.0] * hours)


def test_time_reads_the_hour_window_that_contains_it():
    s = series()
    # 11:20 lies in the 11:00-12:00 window, which Open-Meteo stamps 12:00 (index 2).
    assert s.index_for(datetime(2026, 12, 16, 11, 20, tzinfo=UTC)) == 2
    assert s.index_for(datetime(2026, 12, 16, 11, 0, tzinfo=UTC)) == 1
    assert s.index_for(datetime(2026, 12, 16, 20, 0, tzinfo=UTC)) is None


def test_effective_wind_is_gust_or_higher_sustained():
    s = series()
    wx = s.at(datetime(2026, 12, 16, 12, tzinfo=UTC))
    assert wx.effective_wind_mph == 12.0
    calm_gust = weather.HourlyWeather(NOW, 30, 25, 0, 0)
    assert calm_gust.effective_wind_mph == 30


def test_missing_values():
    s = weather.Series(datetime(2026, 12, 16, 10, tzinfo=UTC), [None, 5.0], [None, None],
                       [None, None], [None, 0.2])
    assert s.at_index(0) is None
    wx = s.at_index(1)
    assert (wx.gust_mph, wx.rain_in_hr, wx.snow_in_hr) == (5.0, 0.0, 0.2)


def test_forecast_horizon_is_sixteen_days_from_utc_midnight():
    assert weather.forecast_horizon(NOW) == datetime(2026, 12, 31, 23, tzinfo=UTC)
    assert weather.is_beyond_forecast(datetime(2027, 1, 1, 0, 30, tzinfo=UTC), NOW)


@responses.activate
def test_one_batched_request_with_deduplicated_points_and_units():
    def reply(request):
        q = parse_qs(urlparse(request.url).query)
        lats = q["latitude"][0].split(",")
        lons = q["longitude"][0].split(",")
        import json
        return 200, {}, json.dumps(open_meteo(lats, lons, NOW.replace(minute=0), 60))

    responses.add_callback(responses.GET, API, callback=reply)
    # The first two points snap to the same 0.1 degree cell.
    pts = [(41.01, -90.02), (40.98, -89.99), (39.5, -95.0)]
    out = weather.get_series(pts, NOW, NOW + timedelta(hours=5), NOW)
    assert len(responses.calls) == 1
    q = parse_qs(urlparse(responses.calls[0].request.url).query)
    assert q["latitude"] == ["41.0,39.5"]
    assert q["wind_speed_unit"] == ["mph"] and q["precipitation_unit"] == ["inch"]
    assert q["start_hour"] == ["2026-12-16T10:00"]
    assert out[0] is out[1] and out[2] is not None

    # Second call is served from the cache.
    weather.get_series(pts, NOW, NOW + timedelta(hours=5), NOW)
    assert len(responses.calls) == 1


@responses.activate
def test_window_beyond_forecast_returns_none_without_calling():
    far = NOW + timedelta(days=20)
    assert weather.get_series([(40, -90)], far, far + timedelta(hours=3), NOW) == [None]
    assert len(responses.calls) == 0


@responses.activate
def test_overload_is_retried(monkeypatch):
    monkeypatch.setattr("trips.http.time.sleep", lambda s: None)
    responses.get(API, json={"error": True, "reason": "The service is overloaded"})
    responses.get(API, json=open_meteo([40.0], [-90.0], NOW.replace(minute=0), 60))
    out = weather.get_series([(40, -90)], NOW, NOW + timedelta(hours=2), NOW)
    assert out[0] is not None and len(responses.calls) == 2


@responses.activate
def test_persistent_failure_raises(monkeypatch):
    monkeypatch.setattr("trips.http.time.sleep", lambda s: None)
    responses.get(API, status=503)
    with pytest.raises(weather.UpstreamError):
        weather.get_series([(40, -90)], NOW, NOW + timedelta(hours=2), NOW)
