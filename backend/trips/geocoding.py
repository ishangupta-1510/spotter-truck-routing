"""Place search through Photon (komoot's OpenStreetMap geocoder). Results lean toward the US."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from typing import Any

from django.conf import settings
from django.core.cache import cache

from .http import get_json

CACHE_TTL_S = 24 * 3600
# Centre of the contiguous US: ranks US matches first without excluding other countries.
US_BIAS = {"lat": 39.8, "lon": -98.6, "zoom": 4, "location_bias_scale": 0.3}


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lon: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _label(props: dict[str, Any]) -> str:
    """Label as name, city, state; non-US places also get the country."""
    street = " ".join(p for p in (props.get("housenumber"), props.get("street")) if p)
    parts: list[str] = []
    for value in (props.get("name") or street, props.get("city"), props.get("state")):
        if value and value not in parts:
            parts.append(value)
    if props.get("countrycode", "").upper() != "US" and props.get("country"):
        parts.append(props["country"])
    return ", ".join(parts) or "Unnamed place"


def search(query: str, limit: int = 6) -> list[Place]:
    query = " ".join(query.split())
    if len(query) < 2:
        return []
    digest = hashlib.sha1(query.lower().encode()).hexdigest()
    key = f"geocode:{digest}:{limit}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    body = get_json(
        "Photon geocoding",
        f"{settings.PHOTON_BASE_URL}/api/",
        {"q": query, "limit": limit, "lang": "en", **US_BIAS},
        timeout=10,
        retries=1,
    )
    places: list[Place] = []
    seen: set[str] = set()
    for feature in body.get("features", []):
        lon, lat = feature["geometry"]["coordinates"]
        label = _label(feature.get("properties", {}))
        if label in seen:
            continue
        seen.add(label)
        places.append(Place(label, float(lat), float(lon)))
    cache.set(key, places, CACHE_TTL_S)
    return places


def resolve(query: str) -> Place | None:
    results = search(query, limit=1)
    return results[0] if results else None
