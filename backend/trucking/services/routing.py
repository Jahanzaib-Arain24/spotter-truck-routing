"""Routing providers (SPOTTER_BUILD_GUIDE.md, Sections 3 and 6).

Mapbox Directions is the primary provider; the public OSRM demo server is
the fallback when no MAPBOX_TOKEN is configured. Both normalize to the
same route structure (Section 6):

    {id, summary, distance_mi, duration_min, coordinates,
     cumulative_miles, cumulative_seconds}

with the cumulative arrays aligned to `coordinates`. Results are cached
by (origin, destination) for 10 minutes (Django LocMemCache, Section 3).
The routing profile is the provider's normal driving profile, not a
truck-specific one (A11).
"""

import requests
from django.conf import settings
from django.core.cache import cache

from . import geo

METERS_PER_MILE = 1609.344
CACHE_TTL_SECONDS = 600  # 10 minutes (Section 6)
REQUEST_TIMEOUT_SECONDS = 10

MAPBOX_DIRECTIONS_URL = "https://api.mapbox.com/directions/v5/mapbox/driving"
OSRM_DIRECTIONS_URL = "https://router.project-osrm.org/route/v1/driving"


class RoutingError(Exception):
    """Raised when no usable routes can be obtained from a provider."""


def _cumulative(values: list[float]) -> list[float]:
    """Prefix sums starting at 0, aligned to polyline vertices."""
    result = [0.0]
    for value in values:
        result.append(result[-1] + value)
    return result


def _normalize_route(raw: dict, index: int) -> dict:
    """Normalize one Mapbox/OSRM route object to the Section 6 shape.

    Cumulative miles/seconds come from the provider's per-segment
    annotations when present; otherwise miles come from the geometry and
    the total duration is distributed proportionally to distance.
    """
    coordinates = raw["geometry"]["coordinates"]
    leg = raw["legs"][0] if raw.get("legs") else {}
    annotation = leg.get("annotation") or {}
    seg_distances = annotation.get("distance")
    seg_durations = annotation.get("duration")

    if (
        seg_distances is not None
        and seg_durations is not None
        and len(seg_distances) == len(coordinates) - 1
        and len(seg_durations) == len(coordinates) - 1
    ):
        cumulative_miles = _cumulative([d / METERS_PER_MILE for d in seg_distances])
        cumulative_seconds = _cumulative([float(d) for d in seg_durations])
    else:
        cumulative_miles = geo.cumulative_miles_for(coordinates)
        total_miles = cumulative_miles[-1]
        total_seconds = float(raw["duration"])
        if total_miles > 0:
            cumulative_seconds = [
                total_seconds * (miles / total_miles) for miles in cumulative_miles
            ]
        else:
            cumulative_seconds = [0.0 for _ in cumulative_miles]

    return {
        "id": f"route-{index + 1}",
        "summary": leg.get("summary", ""),
        "distance_mi": raw["distance"] / METERS_PER_MILE,
        "duration_min": raw["duration"] / 60,
        "coordinates": coordinates,
        "cumulative_miles": cumulative_miles,
        "cumulative_seconds": cumulative_seconds,
    }


def _parse_routes(data: dict, provider_name: str) -> list[dict]:
    """Validate a provider response and normalize its routes."""
    code = data.get("code")
    if code == "NoRoute":
        raise RoutingError(f"No route found between origin and destination ({provider_name}).")
    if code != "Ok":
        raise RoutingError(f"{provider_name} routing failed with code '{code}'.")
    routes = data.get("routes") or []
    if not routes:
        raise RoutingError(f"No route found between origin and destination ({provider_name}).")
    return [_normalize_route(raw, index) for index, raw in enumerate(routes)]


class RoutingProvider:
    """Base class: shared caching and response handling for providers."""

    name = "provider"

    def get_routes(self, origin: dict, destination: dict) -> list[dict]:
        """Return normalized routes from origin to destination.

        `origin`/`destination` are {lat, lng, label?} dicts. Raises
        RoutingError with a human-readable message on any failure.
        """
        cache_key = (
            f"routes:{self.name}:"
            f"{origin['lat']:.5f},{origin['lng']:.5f}:"
            f"{destination['lat']:.5f},{destination['lng']:.5f}"
        )
        cached = cache.get(cache_key)
        if cached is not None:
            return cached
        routes = self._fetch_routes(origin, destination)
        cache.set(cache_key, routes, CACHE_TTL_SECONDS)
        return routes

    def _fetch_routes(self, origin: dict, destination: dict) -> list[dict]:
        """Fetch and normalize routes from the provider's HTTP API."""
        raise NotImplementedError

    def _get_json(self, url: str, params: dict) -> dict:
        """GET JSON from the provider, mapping failures to RoutingError."""
        try:
            response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
        except requests.Timeout:
            raise RoutingError(f"{self.name} routing request timed out. Please try again.")
        except requests.RequestException as exc:
            raise RoutingError(f"{self.name} routing request failed: {exc}")
        if response.status_code in (401, 403):
            raise RoutingError(
                f"{self.name} rejected the access token (HTTP {response.status_code}); "
                "check that MAPBOX_TOKEN is valid."
            )
        if response.status_code != 200:
            raise RoutingError(
                f"{self.name} routing failed with HTTP {response.status_code}."
            )
        return response.json()


class MapboxProvider(RoutingProvider):
    """Mapbox Directions API v5 (primary provider, guide Section 3)."""

    name = "Mapbox"

    def __init__(self, token: str) -> None:
        """Store the backend-only Mapbox token (never sent to clients)."""
        self._token = token

    def _fetch_routes(self, origin: dict, destination: dict) -> list[dict]:
        if not self._token:
            raise RoutingError(
                "MAPBOX_TOKEN is not configured. Set MAPBOX_TOKEN in the backend "
                "environment, or leave it empty to use the OSRM fallback provider."
            )
        coords = (
            f"{origin['lng']},{origin['lat']};"
            f"{destination['lng']},{destination['lat']}"
        )
        data = self._get_json(
            f"{MAPBOX_DIRECTIONS_URL}/{coords}",
            params={
                "alternatives": "true",
                "geometries": "geojson",
                "overview": "full",
                "annotations": "distance,duration",
                "access_token": self._token,
            },
        )
        return _parse_routes(data, self.name)


class OsrmProvider(RoutingProvider):
    """Public OSRM demo server (fallback provider, guide Section 3).

    Best-effort only: the demo server has no uptime guarantees.
    """

    name = "OSRM"

    def __init__(self, base_url: str = OSRM_DIRECTIONS_URL) -> None:
        """Store the OSRM base URL (overridable in tests/self-hosting)."""
        self._base_url = base_url

    def _fetch_routes(self, origin: dict, destination: dict) -> list[dict]:
        coords = (
            f"{origin['lng']},{origin['lat']};"
            f"{destination['lng']},{destination['lat']}"
        )
        data = self._get_json(
            f"{self._base_url}/{coords}",
            params={
                "alternatives": 3,
                "geometries": "geojson",
                "overview": "full",
                "annotations": "distance,duration",
            },
        )
        return _parse_routes(data, self.name)


def get_provider() -> RoutingProvider:
    """Pick the provider: Mapbox when a token is configured, else OSRM."""
    token = getattr(settings, "MAPBOX_TOKEN", "")
    if token:
        return MapboxProvider(token)
    return OsrmProvider()
