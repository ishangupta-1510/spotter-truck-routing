import re

import pytest
import responses

from trips import routing
from trips.geo import METERS_PER_MILE

from .fakes import bent, line, osrm_route

ORIGIN, DEST = (40.0, -100.0), (40.0, -90.0)
OSRM = re.compile(r"https://router\.project-osrm\.org/route/v1/driving/.*")


def test_truck_seconds_scale_and_cap():
    mile = METERS_PER_MILE
    # 60 mph car -> 54 mph truck
    assert routing.truck_seconds(60 * mile, 3600) == pytest.approx(60 / 54 * 3600)
    # 80 mph car is capped at 65 mph
    assert routing.truck_seconds(80 * mile, 3600) == pytest.approx(80 / 65 * 3600)
    # zero-duration segment falls back to the cap speed
    assert routing.truck_seconds(65 * mile, 0) == pytest.approx(3600)


def test_parse_reads_annotations_and_road_summary():
    r = routing.parse_osrm_route(osrm_route(line(ORIGIN, DEST), summary="I 80, I 76"), "osrm")
    assert len(r.points) == 51 and len(r.segment_miles) == 50
    assert r.points[0] == ORIGIN
    assert r.via == "I 80, I 76"
    assert r.driving_s > r.car_seconds  # trucks are slower


def test_parse_falls_back_when_annotations_missing():
    data = osrm_route(line(ORIGIN, DEST))
    data["legs"][0]["annotation"] = {}
    r = routing.parse_osrm_route(data, "osrm")
    assert len(r.segment_seconds) == 50
    assert sum(r.segment_miles) == pytest.approx(r.distance_mi)


@responses.activate
def test_three_osrm_alternatives_need_no_detours():
    routes = [
        osrm_route(line(ORIGIN, DEST)),
        osrm_route(bent(ORIGIN, DEST, (41.5, -95))),
        osrm_route(bent(ORIGIN, DEST, (38.5, -95))),
    ]
    responses.get(OSRM, json={"code": "Ok", "routes": routes})
    result, warnings = routing.get_routes(ORIGIN, DEST)
    assert len(result) == 3 and warnings == []
    assert len(responses.calls) == 1
    assert [r.driving_s for r in result] == sorted(r.driving_s for r in result)


@responses.activate
def test_detours_fill_up_to_three_and_skip_duplicates():
    main = osrm_route(line(ORIGIN, DEST))
    responses.get(OSRM, json={"code": "Ok", "routes": [main]})
    # First detour retraces the main route (duplicate), next two are distinct.
    responses.get(OSRM, json={"code": "Ok", "routes": [main]})
    responses.get(OSRM, json={"code": "Ok", "routes": [osrm_route(bent(ORIGIN, DEST, (41.2, -95)))]})
    responses.get(OSRM, json={"code": "Ok", "routes": [osrm_route(bent(ORIGIN, DEST, (38.8, -95)))]})
    result, warnings = routing.get_routes(ORIGIN, DEST)
    assert len(result) == 3 and warnings == []
    assert [r.source for r in result].count("detour") == 2
    # alternatives request + three via requests, each with three waypoints
    assert len(responses.calls) == 4
    assert all(call.request.url.count(";") == 2 for call in responses.calls[1:])


@responses.activate
def test_warns_when_fewer_than_three_routes_exist():
    main = osrm_route(line(ORIGIN, DEST))
    responses.get(OSRM, json={"code": "Ok", "routes": [main]})
    result, warnings = routing.get_routes(ORIGIN, DEST)
    assert len(result) == 1
    assert "Only 1 distinct route" in warnings[0]


@responses.activate
def test_no_route_error():
    responses.get(OSRM, status=400, json={"code": "NoRoute", "message": "Impossible route"})
    with pytest.raises(routing.NoRouteError):
        routing.get_routes(ORIGIN, DEST)


@responses.activate
def test_routes_are_cached():
    routes = [osrm_route(line(ORIGIN, DEST)), osrm_route(bent(ORIGIN, DEST, (41.5, -95))),
              osrm_route(bent(ORIGIN, DEST, (38.5, -95)))]
    responses.get(OSRM, json={"code": "Ok", "routes": routes})
    routing.get_routes(ORIGIN, DEST)
    routing.get_routes(ORIGIN, DEST)
    assert len(responses.calls) == 1
