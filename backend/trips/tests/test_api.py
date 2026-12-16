import json
import math
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
import responses
from rest_framework.test import APIClient

from .fakes import bent, line, open_meteo, osrm_route

ORIGIN, DEST = (40.0, -100.0), (40.0, -90.0)
OSRM = re.compile(r"https://router\.project-osrm\.org/route/v1/driving/.*")
METEO = re.compile(r"https://api\.open-meteo\.com/v1/forecast.*")
PHOTON = re.compile(r"https://photon\.komoot\.io/api/.*")


def storm_at(lat, lon):
    """A 50 mph gust cell sitting on the straight (fastest) route only."""
    return 50.0 if 39.6 <= lat <= 40.4 and -96 <= lon <= -94 else 8.0


def meteo_callback(request):
    q = parse_qs(urlparse(request.url).query)
    lats = [float(v) for v in q["latitude"][0].split(",")]
    lons = [float(v) for v in q["longitude"][0].split(",")]
    start = datetime.strptime(q["start_hour"][0], "%Y-%m-%dT%H:%M")
    end = datetime.strptime(q["end_hour"][0], "%Y-%m-%dT%H:%M")
    hours = int((end - start).total_seconds() // 3600) + 1
    items = [open_meteo([la], [lo], start, hours, gust=storm_at(la, lo)) for la, lo in zip(lats, lons)]
    return 200, {}, json.dumps(items)


@pytest.fixture
def services():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.get(OSRM, json={"code": "Ok", "routes": [
            osrm_route(line(ORIGIN, DEST), summary="I 80"),
            osrm_route(bent(ORIGIN, DEST, (41.5, -95)), summary="US 30"),
            osrm_route(bent(ORIGIN, DEST, (38.5, -95)), summary="I 70"),
        ]})
        rsps.add_callback(responses.GET, METEO, callback=meteo_callback)
        rsps.get(PHOTON, json={"features": [{
            "geometry": {"coordinates": [-87.62, 41.87]},
            "properties": {"name": "Chicago", "state": "Illinois", "countrycode": "US"},
        }]})
        yield rsps


def payload(**overrides):
    body = {
        "origin": {"label": "Origin", "lat": ORIGIN[0], "lon": ORIGIN[1]},
        "destination": {"label": "Destination", "lat": DEST[0], "lon": DEST[1]},
        "departure": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "load_lb": 35000,
        "interval_mi": 25,
    }
    body.update(overrides)
    return body


def post(body):
    return APIClient().post("/api/plan", body, format="json")


def test_plan_returns_three_ranked_routes_and_avoids_the_storm(services):
    res = post(payload())
    assert res.status_code == 200, res.content
    data = res.json()
    routes = {r["id"]: r for r in data["routes"]}
    assert set(routes) == {"A", "B", "C"}
    fastest = routes["A"]
    assert fastest["via"] == "I 80"
    assert fastest["risk"]["miles_by_level"]["No Travel"] > 0  # 50 mph gust with 35,000 lb
    assert fastest["rank"] == 3 and not fastest["recommended"]
    assert data["recommended_id"] != "A"
    assert "Beats the fastest route, Route A, on No Travel miles" in data["recommendation"]
    for r in data["routes"]:
        cps = r["checkpoints"]
        assert cps[0]["mile"] == 0 and cps[-1]["mile"] == r["distance_mi"]
        assert sum(c["segment_mi"] for c in cps) == pytest.approx(r["distance_mi"], abs=0.1)
        etas = [c["eta"] for c in cps]
        assert etas == sorted(etas)
        assert all(c["level"] is not None for c in cps)
        assert sum(r["risk"]["miles_by_level"].values()) == pytest.approx(r["distance_mi"], abs=0.1)


def test_load_changes_the_level(services):
    light = post(payload(load_lb=20000)).json()
    a = next(r for r in light["routes"] if r["id"] == "A")
    assert a["risk"]["miles_by_level"]["No Travel"] == 0
    assert a["risk"]["miles_by_level"]["Severe"] > 0


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_interval_sets_checkpoint_count(services, interval):
    data = post(payload(interval_mi=interval)).json()
    for route in data["routes"]:
        cps = route["checkpoints"]
        assert len(cps) == math.ceil(route["distance_mi"] / interval) + 1
        assert [c["mile"] for c in cps[:-1]] == [i * interval for i in range(len(cps) - 1)]


def test_free_text_places_are_geocoded(services):
    res = post(payload(origin="Chicago"))
    assert res.status_code == 200
    assert res.json()["origin"]["label"] == "Chicago, Illinois"


@pytest.mark.parametrize(
    "overrides, field",
    [
        ({"interval_mi": 15}, "interval_mi"),
        ({"load_lb": -5}, "load_lb"),
        ({"load_lb": 120000}, "load_lb"),
        ({"departure": "2020-01-01T00:00:00Z"}, "departure"),
        ({"origin": {"lat": 200, "lon": 0}}, "origin"),
    ],
)
def test_validation_errors(overrides, field):
    res = post(payload(**overrides))
    assert res.status_code == 400
    assert field in res.json()["fields"]


def test_upstream_failure_is_a_502(monkeypatch):
    monkeypatch.setattr("trips.http.time.sleep", lambda s: None)
    with responses.RequestsMock() as rsps:
        rsps.get(OSRM, status=503)
        res = post(payload())
    assert res.status_code == 502
    assert "OSRM" in res.json()["error"]


def test_heatmap_has_49_hours_per_cell(services):
    res = APIClient().get(
        "/api/heatmap", {"south": 38.5, "west": -100, "north": 41.5, "east": -90, "load_lb": 35000}
    )
    assert res.status_code == 200, res.content
    data = res.json()
    assert data["hours"] == 49
    assert len(data["levels"]) == data["rows"] * data["cols"]
    assert all(len(cell) == 49 for cell in data["levels"])
    assert max(max(cell) for cell in data["levels"]) == 4  # the storm cell, for 35,000 lb
    assert data["bounds"]["south"] < 38.5 and data["bounds"]["north"] > 41.5


def test_heatmap_rejects_bad_bounds():
    res = APIClient().get(
        "/api/heatmap", {"south": 42, "west": -100, "north": 41, "east": -90, "load_lb": 1}
    )
    assert res.status_code == 400


def test_geocode_endpoint(services):
    res = APIClient().get("/api/geocode", {"q": "Chicago"})
    assert res.json()["results"][0] == {"label": "Chicago, Illinois", "lat": 41.87, "lon": -87.62}
