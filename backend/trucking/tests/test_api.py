"""Phase 5 API tests (guide Section 8): POST /api/analyze/, GET /api/geocode/.

All external HTTP (Mapbox directions/geocoding, Open-Meteo) is mocked
with `responses`. Departure times are computed from the real clock so the
departure-window validation (Section 8) behaves deterministically.
"""

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
import responses
from django.core.cache import cache
from rest_framework.test import APIClient

MAPBOX_DIRECTIONS_URL = (
    "https://api.mapbox.com/directions/v5/mapbox/driving/-87.63,41.88;-104.99,39.74"
)
MAPBOX_GEOCODE_URL = "https://api.mapbox.com/geocoding/v5/mapbox.places/chicago.json"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


@pytest.fixture(autouse=True)
def setup_api(settings) -> None:
    """Fake Mapbox token + clean caches for every API test."""
    settings.MAPBOX_TOKEN = "pk.test"
    cache.clear()
    yield
    cache.clear()


def mapbox_route(summary: str) -> dict:
    """One Mapbox route: 3 vertices, 300 km, 3 hours, with annotations."""
    return {
        "distance": 300_000,
        "duration": 10_800,
        "geometry": {
            "type": "LineString",
            "coordinates": [[-87.63, 41.88], [-90.0, 42.0], [-104.99, 39.74]],
        },
        "legs": [
            {
                "summary": summary,
                "annotation": {"distance": [100_000, 200_000], "duration": [3600, 7200]},
            }
        ],
    }


def make_weather_callback(wind_mph: float):
    """Build a forecast callback serving constant wind for every location."""

    def callback(request):
        """Return one location object per requested coordinate."""
        query = parse_qs(urlparse(request.url).query)
        count = len(query["latitude"][0].split(","))
        start = datetime(2026, 12, 1, tzinfo=timezone.utc)
        times = [
            (start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(240)
        ]
        location = {
            "hourly": {
                "time": times,
                "wind_speed_10m": [wind_mph] * 240,
                "wind_gusts_10m": [wind_mph + 5.0] * 240,
                "rain": [0.0] * 240,
                "showers": [0.0] * 240,
                "snowfall": [0.0] * 240,
            }
        }
        return 200, {}, json.dumps([location] * count)

    return callback


weather_callback = make_weather_callback(10.0)  # calm weather
storm_weather_callback = make_weather_callback(60.0)  # >= 55 mph: No Travel


def mock_external_apis() -> None:
    """Mock Mapbox directions (2 routes) and Open-Meteo weather."""
    responses.add(
        responses.GET,
        MAPBOX_DIRECTIONS_URL,
        json={"code": "Ok", "routes": [mapbox_route("I-80 W"), mapbox_route("I-76 W")]},
        status=200,
    )
    responses.add_callback(responses.GET, FORECAST_URL, weather_callback)


def payload(**overrides) -> dict:
    """A valid analyze request, departing in 24 hours."""
    body = {
        "origin": {"lat": 41.88, "lng": -87.63, "label": "Chicago, IL"},
        "destination": {"lat": 39.74, "lng": -104.99, "label": "Denver, CO"},
        "departure_time": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "load_lb": 42000,
        "interval_miles": 25,
    }
    body.update(overrides)
    return body


@pytest.mark.django_db
@responses.activate
def test_analyze_success_response_shape() -> None:
    """A valid request returns the full Section 8 response structure."""
    mock_external_apis()
    response = APIClient().post("/api/analyze/", payload(), format="json")
    assert response.status_code == 200
    data = response.json()
    assert data["routes_returned"] == 2
    assert len(data["routes"]) == 2
    assert data["recommended_route_id"] == data["routes"][0]["id"]
    assert data["explanation"]
    assert data["warnings"] == []

    first = data["routes"][0]
    assert first["rank"] == 1
    assert first["recommended"] is True
    assert data["routes"][1]["rank"] == 2
    assert first["distance_mi"] == pytest.approx(186.4, abs=0.1)
    assert first["arrival_time"]
    assert len(first["geometry"]["coordinates"]) <= 1500
    assert first["metrics"]["severe_miles"] == 0
    assert first["metrics"]["avg_risk"] == pytest.approx(1.0)

    checkpoint = first["checkpoints"][0]
    assert checkpoint["mile"] == 0
    assert checkpoint["risk"]["level"] == "low"  # mocked wind is 10 mph
    assert checkpoint["risk"]["score"] == 1
    assert checkpoint["weather"]["wind_mph"] == 10.0
    assert checkpoint["weather_unavailable"] is False
    assert checkpoint["eta"]


@pytest.mark.django_db
@responses.activate
def test_analyze_routing_failure_is_502_with_error_shape() -> None:
    """A provider NoRoute surfaces as 502 {error, detail}."""
    responses.add(
        responses.GET,
        MAPBOX_DIRECTIONS_URL,
        json={"code": "NoRoute", "routes": []},
        status=200,
    )
    response = APIClient().post("/api/analyze/", payload(), format="json")
    assert response.status_code == 502
    body = response.json()
    assert body["error"] == "routing_unavailable"
    assert "No route" in body["detail"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "overrides",
    [
        {"load_lb": 90_000},  # above the 80,000 lb cap
        {"load_lb": -1},
        {"interval_miles": 15},  # not one of 10/25/50
        {"origin": {"lat": 41.88, "lng": -87.63}, "destination": {"lat": 41.88, "lng": -87.63}},
    ],
)
def test_analyze_validation_errors_are_400(overrides: dict) -> None:
    """Field and cross-field validation failures return 400 {error, detail}."""
    response = APIClient().post("/api/analyze/", payload(**overrides), format="json")
    assert response.status_code == 400
    assert response.json()["error"] == "validation_error"


@pytest.mark.django_db
def test_analyze_missing_origin_is_400() -> None:
    """A missing required field returns 400, not a server error."""
    body = payload()
    del body["origin"]
    response = APIClient().post("/api/analyze/", body, format="json")
    assert response.status_code == 400
    assert response.json()["error"] == "validation_error"


@pytest.mark.django_db
def test_analyze_departure_in_past_is_400() -> None:
    """Departures more than ~1 hour in the past are rejected (Section 8)."""
    past = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    response = APIClient().post(
        "/api/analyze/", payload(departure_time=past), format="json"
    )
    assert response.status_code == 400
    assert "past" in response.json()["detail"]


@pytest.mark.django_db
def test_analyze_departure_beyond_forecast_is_400() -> None:
    """Departures beyond the 7-day forecast horizon are rejected."""
    future = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    response = APIClient().post(
        "/api/analyze/", payload(departure_time=future), format="json"
    )
    assert response.status_code == 400
    assert "forecast" in response.json()["detail"]


@pytest.mark.django_db
@responses.activate
def test_geocode_endpoint_returns_results() -> None:
    """GET /api/geocode/?q=chicago proxies Mapbox place search."""
    responses.add(
        responses.GET,
        MAPBOX_GEOCODE_URL,
        json={
            "features": [
                {
                    "place_name": "Chicago, Illinois, United States",
                    "center": [-87.6298, 41.8781],
                }
            ]
        },
        status=200,
    )
    response = APIClient().get("/api/geocode/", {"q": "chicago"})
    assert response.status_code == 200
    assert response.json()["results"] == [
        {"label": "Chicago, Illinois, United States", "lat": 41.8781, "lng": -87.6298}
    ]


@pytest.mark.django_db
def test_geocode_missing_query_is_400() -> None:
    """GET /api/geocode/ without ?q= returns 400 {error, detail}."""
    response = APIClient().get("/api/geocode/")
    assert response.status_code == 400
    assert response.json()["error"] == "validation_error"


@pytest.mark.django_db
@responses.activate
def test_analyze_weather_down_warns_and_does_not_crash() -> None:
    """Section 16 QA: Open-Meteo down -> 200, unknown risk, warning shown.

    Checkpoints must never be silently treated as Low: their risk level
    is "unknown", they carry weather_unavailable=true, and the response
    warnings tell the user (Sections 6 and 10).
    """
    responses.add(
        responses.GET,
        MAPBOX_DIRECTIONS_URL,
        json={"code": "Ok", "routes": [mapbox_route("I-80 W"), mapbox_route("I-76 W")]},
        status=200,
    )
    responses.add(responses.GET, FORECAST_URL, status=500)
    response = APIClient().post("/api/analyze/", payload(), format="json")
    assert response.status_code == 200
    data = response.json()
    assert any("Weather unavailable" in w for w in data["warnings"])
    first = data["routes"][0]
    assert first["metrics"]["avg_risk"] is None
    for route in data["routes"]:
        for checkpoint in route["checkpoints"]:
            assert checkpoint["weather_unavailable"] is True
            assert checkpoint["risk"]["level"] == "unknown"


@pytest.mark.django_db
@responses.activate
def test_analyze_all_routes_no_travel_shows_do_not_travel_warning() -> None:
    """A7 + Section 16 QA: 60 mph wind everywhere -> every route contains
    No Travel miles and the response carries the do-not-travel warning."""
    responses.add(
        responses.GET,
        MAPBOX_DIRECTIONS_URL,
        json={"code": "Ok", "routes": [mapbox_route("I-80 W"), mapbox_route("I-76 W")]},
        status=200,
    )
    responses.add_callback(responses.GET, FORECAST_URL, storm_weather_callback)
    response = APIClient().post("/api/analyze/", payload(), format="json")
    assert response.status_code == 200
    data = response.json()
    assert any(w.startswith("Do not travel") for w in data["warnings"])
    for route in data["routes"]:
        assert route["metrics"]["no_travel_miles"] > 0
        assert route["checkpoints"][0]["risk"]["level"] == "no_travel"
