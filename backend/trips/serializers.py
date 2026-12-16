"""Request validation for the API."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from rest_framework import serializers

from .sampling import ALLOWED_INTERVALS_MI
from .weather import forecast_horizon

MAX_LOAD_LB = 80_000  # US federal gross weight limit; a load cannot exceed it


class PlaceField(serializers.Field):
    """Either free text ("Chicago, IL") or a picked suggestion {label, lat, lon}."""

    def to_internal_value(self, data):
        if isinstance(data, str):
            text = data.strip()
            if len(text) < 2:
                raise serializers.ValidationError("Enter a place name.")
            return {"query": text}
        if isinstance(data, dict):
            try:
                lat, lon = float(data["lat"]), float(data["lon"])
            except (KeyError, TypeError, ValueError):
                raise serializers.ValidationError("Place needs numeric lat and lon.") from None
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise serializers.ValidationError("Coordinates out of range.")
            return {"label": str(data.get("label") or f"{lat:.4f}, {lon:.4f}"), "lat": lat, "lon": lon}
        raise serializers.ValidationError("Expected a place name or {label, lat, lon}.")

    def to_representation(self, value):
        return value


class PlanRequestSerializer(serializers.Serializer):
    origin = PlaceField()
    destination = PlaceField()
    departure = serializers.DateTimeField(default_timezone=UTC)
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)
    interval_mi = serializers.ChoiceField(choices=ALLOWED_INTERVALS_MI)
    apply_hos = serializers.BooleanField(default=True)

    def validate_departure(self, value: datetime) -> datetime:
        now = datetime.now(UTC)
        if value < now - timedelta(hours=1):
            raise serializers.ValidationError("Departure cannot be in the past.")
        if value > forecast_horizon(now):
            raise serializers.ValidationError(
                "Departure must fall inside the 16-day weather forecast range."
            )
        return value


class HeatmapRequestSerializer(serializers.Serializer):
    south = serializers.FloatField(min_value=-85, max_value=85)
    west = serializers.FloatField(min_value=-180, max_value=180)
    north = serializers.FloatField(min_value=-85, max_value=85)
    east = serializers.FloatField(min_value=-180, max_value=180)
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)

    def validate(self, attrs):
        if attrs["south"] >= attrs["north"] or attrs["west"] >= attrs["east"]:
            raise serializers.ValidationError("Bounds must have south < north and west < east.")
        if attrs["north"] - attrs["south"] > 40 or attrs["east"] - attrs["west"] > 60:
            raise serializers.ValidationError("Area too large for a corridor heatmap.")
        return attrs
