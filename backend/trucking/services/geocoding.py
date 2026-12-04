"""Place search via the Mapbox Geocoding API (guide Sections 3, 8; A9).

Results are normalized to {label, lat, lng} dicts, at most 5, restricted
to the US (A9: `country=us`). The Mapbox token stays backend-only.
"""

from urllib.parse import quote

import requests
from django.conf import settings

MAPBOX_GEOCODING_URL = "https://api.mapbox.com/geocoding/v5/mapbox.places"
REQUEST_TIMEOUT_SECONDS = 10
MAX_RESULTS = 5  # Section 8


class GeocodingError(Exception):
    """Raised when place search cannot be performed."""


def geocode(query: str, limit: int = MAX_RESULTS) -> list[dict]:
    """Search for US places matching `query`.

    Returns up to `limit` results as {label, lat, lng} dicts (possibly an
    empty list). Raises GeocodingError when the token is missing/invalid
    or the request fails.
    """
    token = getattr(settings, "MAPBOX_TOKEN", "")
    if not token:
        raise GeocodingError(
            "MAPBOX_TOKEN is not configured, so place search is unavailable. "
            "Set MAPBOX_TOKEN in the backend environment."
        )
    url = f"{MAPBOX_GEOCODING_URL}/{quote(query)}.json"
    try:
        response = requests.get(
            url,
            params={
                "access_token": token,
                "country": "us",  # A9: US trips only
                "limit": limit,
                "autocomplete": "true",
            },
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.Timeout:
        raise GeocodingError("Mapbox geocoding request timed out. Please try again.")
    except requests.RequestException as exc:
        raise GeocodingError(f"Mapbox geocoding request failed: {exc}")
    if response.status_code in (401, 403):
        raise GeocodingError(
            f"Mapbox rejected the access token (HTTP {response.status_code}); "
            "check that MAPBOX_TOKEN is valid."
        )
    if response.status_code != 200:
        raise GeocodingError(
            f"Mapbox geocoding failed with HTTP {response.status_code}."
        )
    features = response.json().get("features") or []
    results = []
    for feature in features[:limit]:
        center = feature.get("center") or []
        if len(center) != 2:
            continue
        results.append(
            {"label": feature.get("place_name", ""), "lat": center[1], "lng": center[0]}
        )
    return results
