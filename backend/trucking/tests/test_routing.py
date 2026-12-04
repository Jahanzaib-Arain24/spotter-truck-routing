"""Phase 3 tests for services/routing.py (guide Sections 3, 6, 12).

All HTTP is mocked with the `responses` library using realistic
Mapbox/OSRM-shaped JSON. No real API calls happen in tests.
"""

import pytest
import requests
import responses
from django.core.cache import cache

from trucking.services import routing

ORIGIN = {"lat": 41.88, "lng": -87.63, "label": "Chicago, IL"}
DESTINATION = {"lat": 39.74, "lng": -104.99, "label": "Denver, CO"}

MAPBOX_URL = "https://api.mapbox.com/directions/v5/mapbox/driving/-87.63,41.88;-104.99,39.74"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving/-87.63,41.88;-104.99,39.74"


@pytest.fixture(autouse=True)
def clear_cache() -> None:
    """Routing results are cached for 10 minutes; isolate every test."""
    cache.clear()
    yield
    cache.clear()


def mapbox_route(summary: str, with_annotations: bool = True) -> dict:
    """One realistic Mapbox route: 3 vertices, 300 km, 3 hours."""
    leg = {"summary": summary}
    if with_annotations:
        leg["annotation"] = {
            "distance": [100_000, 200_000],  # meters per segment
            "duration": [3600, 7200],  # seconds per segment
        }
    return {
        "distance": 300_000,
        "duration": 10_800,
        "geometry": {
            "type": "LineString",
            "coordinates": [[-87.63, 41.88], [-90.0, 42.0], [-104.99, 39.74]],
        },
        "legs": [leg],
    }


@responses.activate
def test_mapbox_routes_are_normalized() -> None:
    """Mapbox JSON normalizes to the Section 6 route structure."""
    responses.add(
        responses.GET,
        MAPBOX_URL,
        json={"code": "Ok", "routes": [mapbox_route("I-80 W"), mapbox_route("I-76 W")]},
        status=200,
    )
    routes = routing.MapboxProvider("pk.test").get_routes(ORIGIN, DESTINATION)
    assert len(routes) == 2
    first = routes[0]
    assert first["id"] == "route-1"
    assert routes[1]["id"] == "route-2"
    assert first["summary"] == "I-80 W"
    assert first["distance_mi"] == pytest.approx(300_000 / 1609.344)
    assert first["duration_min"] == pytest.approx(180.0)
    # Cumulative arrays come from the annotations, aligned to coordinates.
    assert first["cumulative_miles"][0] == 0.0
    assert first["cumulative_miles"][1] == pytest.approx(100_000 / 1609.344)
    assert first["cumulative_miles"][2] == pytest.approx(300_000 / 1609.344)
    assert first["cumulative_seconds"] == [0.0, 3600.0, 10_800.0]
    assert len(first["cumulative_miles"]) == len(first["coordinates"])


@responses.activate
def test_missing_annotations_distribute_duration_by_distance() -> None:
    """Without annotations, duration is spread proportionally to distance."""
    responses.add(
        responses.GET,
        MAPBOX_URL,
        json={"code": "Ok", "routes": [mapbox_route("I-80 W", with_annotations=False)]},
        status=200,
    )
    (route,) = routing.MapboxProvider("pk.test").get_routes(ORIGIN, DESTINATION)
    assert route["cumulative_seconds"][0] == 0.0
    assert route["cumulative_seconds"][-1] == pytest.approx(10_800.0)
    # Seconds at each vertex are the same fraction of the total duration as
    # the vertex's miles are of the total geometry miles.
    fraction = route["cumulative_miles"][1] / route["cumulative_miles"][-1]
    assert route["cumulative_seconds"][1] == pytest.approx(10_800.0 * fraction)
    assert route["cumulative_seconds"][1] > 0  # monotonic progress


@responses.activate
def test_fewer_than_three_routes_is_not_an_error() -> None:
    """Providers may return 1-2 routes; whatever exists is returned."""
    responses.add(
        responses.GET,
        MAPBOX_URL,
        json={"code": "Ok", "routes": [mapbox_route("Only Way")]},
        status=200,
    )
    routes = routing.MapboxProvider("pk.test").get_routes(ORIGIN, DESTINATION)
    assert len(routes) == 1


@responses.activate
def test_no_route_found_raises_clear_error() -> None:
    """A NoRoute response raises RoutingError, not a silent empty list."""
    responses.add(
        responses.GET, MAPBOX_URL, json={"code": "NoRoute", "routes": []}, status=200
    )
    with pytest.raises(routing.RoutingError, match="No route"):
        routing.MapboxProvider("pk.test").get_routes(ORIGIN, DESTINATION)


@responses.activate
def test_timeout_raises_clear_error() -> None:
    """A provider timeout surfaces as a RoutingError mentioning the timeout."""
    responses.add(
        responses.GET, MAPBOX_URL, body=requests.exceptions.ConnectTimeout()
    )
    with pytest.raises(routing.RoutingError, match="timed out"):
        routing.MapboxProvider("pk.test").get_routes(ORIGIN, DESTINATION)


@responses.activate
def test_invalid_token_raises_clear_error() -> None:
    """HTTP 401 from Mapbox raises a RoutingError about the token."""
    responses.add(
        responses.GET, MAPBOX_URL, json={"message": "Not Authorized"}, status=401
    )
    with pytest.raises(routing.RoutingError, match="token"):
        routing.MapboxProvider("pk.bad").get_routes(ORIGIN, DESTINATION)


def test_mapbox_provider_without_token_raises_clear_error() -> None:
    """Constructing the flow with no token fails clearly, before any HTTP."""
    with pytest.raises(routing.RoutingError, match="MAPBOX_TOKEN"):
        routing.MapboxProvider("").get_routes(ORIGIN, DESTINATION)


@responses.activate
def test_routes_are_cached_for_repeated_calls() -> None:
    """A second identical request is served from cache (no second HTTP call)."""
    responses.add(
        responses.GET,
        MAPBOX_URL,
        json={"code": "Ok", "routes": [mapbox_route("I-80 W")]},
        status=200,
    )
    provider = routing.MapboxProvider("pk.test")
    provider.get_routes(ORIGIN, DESTINATION)
    provider.get_routes(ORIGIN, DESTINATION)
    assert len(responses.calls) == 1


@responses.activate
def test_osrm_provider_normalizes_routes() -> None:
    """The OSRM fallback speaks the same normalized route structure."""
    osrm_route = mapbox_route("I-80 W")
    responses.add(
        responses.GET,
        OSRM_URL,
        json={"code": "Ok", "routes": [osrm_route, osrm_route, osrm_route]},
        status=200,
    )
    routes = routing.OsrmProvider().get_routes(ORIGIN, DESTINATION)
    assert len(routes) == 3
    assert routes[2]["id"] == "route-3"
    assert routes[0]["distance_mi"] == pytest.approx(300_000 / 1609.344)


@responses.activate
def test_osrm_no_route_raises_clear_error() -> None:
    """OSRM NoRoute also raises a clear RoutingError."""
    responses.add(responses.GET, OSRM_URL, json={"code": "NoRoute", "routes": []}, status=200)
    with pytest.raises(routing.RoutingError, match="No route"):
        routing.OsrmProvider().get_routes(ORIGIN, DESTINATION)


def test_get_provider_prefers_mapbox_when_token_configured(settings) -> None:
    """MAPBOX_TOKEN set -> MapboxProvider (guide Section 3)."""
    settings.MAPBOX_TOKEN = "pk.test"
    assert isinstance(routing.get_provider(), routing.MapboxProvider)


def test_get_provider_falls_back_to_osrm_without_token(settings) -> None:
    """No MAPBOX_TOKEN -> OSRM demo server fallback (guide Section 3)."""
    settings.MAPBOX_TOKEN = ""
    assert isinstance(routing.get_provider(), routing.OsrmProvider)
