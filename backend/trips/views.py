"""HTTP layer: validate, call the domain modules, map failures to status codes."""

from __future__ import annotations

import logging

from django.conf import settings
from django.http import FileResponse, Http404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from . import geocoding, heatmap, planner
from .geocoding import Place
from .http import UpstreamError
from .routing import NoRouteError
from .serializers import HeatmapRequestSerializer, PlanRequestSerializer

log = logging.getLogger(__name__)


class PlaceNotFound(Exception):
    pass


def exception_handler(exc, context):
    """Turns domain failures into JSON errors the UI can show as-is."""
    if isinstance(exc, UpstreamError):
        log.warning("upstream failure: %s", exc)
        return Response(
            {"error": f"{exc.service} is unavailable right now ({exc.message}). Try again shortly."},
            status=status.HTTP_502_BAD_GATEWAY,
        )
    if isinstance(exc, NoRouteError):
        return Response(
            {"error": "No drivable route connects these places."},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if isinstance(exc, PlaceNotFound):
        return Response({"error": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    response = drf_exception_handler(exc, context)
    if response is not None and isinstance(response.data, dict) and "error" not in response.data:
        response.data = {"error": "Invalid request.", "fields": response.data}
    return response


def _to_place(value: dict, role: str) -> Place:
    if "query" not in value:
        return Place(value["label"], value["lat"], value["lon"])
    place = geocoding.resolve(value["query"])
    if place is None:
        raise PlaceNotFound(f'Could not find the {role} "{value["query"]}".')
    return place


@api_view(["GET"])
def health(request: Request) -> Response:
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode(request: Request) -> Response:
    query = request.query_params.get("q", "")
    return Response({"results": [p.as_dict() for p in geocoding.search(query)]})


@api_view(["POST"])
def plan(request: Request) -> Response:
    serializer = PlanRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    trip = planner.TripRequest(
        origin=_to_place(data["origin"], "origin"),
        destination=_to_place(data["destination"], "destination"),
        departure=data["departure"],
        load_lb=data["load_lb"],
        interval_mi=int(data["interval_mi"]),
        apply_hos=data["apply_hos"],
    )
    return Response(planner.plan_trip(trip))


@api_view(["GET"])
def heatmap_view(request: Request) -> Response:
    serializer = HeatmapRequestSerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    d = serializer.validated_data
    return Response(heatmap.build(d["south"], d["west"], d["north"], d["east"], d["load_lb"]))


def spa_index(request, path: str = ""):
    """Serves the built React app for any non-API path (single-service deploys)."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.is_file():
        raise Http404("Frontend not built. Run `npm run build` in frontend/.")
    return FileResponse(index.open("rb"), content_type="text/html")
