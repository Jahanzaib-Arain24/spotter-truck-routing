"""Phase 8 tests for services/heatmap.py and POST /api/heatmap/.

Guide Sections 8-9: corridor points capped at ~150, one batched
Open-Meteo call, 49 hourly values per point, the Section 9 intensity
mapping, and the user's load changing the classification (load rules).
Open-Meteo is mocked with `responses`; no real HTTP happens.
"""

import json
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
import responses
from django.core.cache import cache
from rest_framework.test import APIClient

from trucking.services import heatmap

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
START = datetime(2026, 12, 6, 0, 0)
HOURS = 49


@pytest.fixture(autouse=True)
def clear_cache() -> None:
    """Forecasts are cached for 30 minutes; isolate every test."""
    cache.clear()
    yield
    cache.clear()


def straight_geometry(
    start: tuple[float, float], end: tuple[float, float], steps: int = 40
) -> list[list[float]]:
    """A straight [lng, lat] polyline between two points."""
    return [
        [
            start[0] + (end[0] - start[0]) * i / steps,
            start[1] + (end[1] - start[1]) * i / steps,
        ]
        for i in range(steps + 1)
    ]


def location_json(**overrides) -> dict:
    """One Open-Meteo location object with 49 constant hourly values."""
    times = [(START + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(HOURS)]
    hourly = {
        "time": times,
        "wind_speed_10m": [10.0] * HOURS,
        "wind_gusts_10m": [15.0] * HOURS,
        "rain": [0.0] * HOURS,
        "showers": [0.0] * HOURS,
        "snowfall": [0.0] * HOURS,
    }
    for key, value in overrides.items():
        hourly[key] = [value] * HOURS
    return {"hourly": hourly}


def mock_open_meteo(**overrides) -> None:
    """Mock Open-Meteo so each response matches the requested locations."""

    def callback(request):
        """Return one location object per requested coordinate pair."""
        query = parse_qs(urlparse(request.url).query)
        count = len(query["latitude"][0].split(","))
        body = json.dumps([location_json(**overrides) for _ in range(count)])
        return 200, {}, body

    responses.add_callback(responses.GET, FORECAST_URL, callback)


SHORT_ROUTE = straight_geometry((-87.63, 41.88), (-88.5, 41.5))  # ~55 miles


def test_corridor_points_are_capped_at_150() -> None:
    """A cross-country route would give >150 raw points; cap holds."""
    long_route = straight_geometry((-87.0, 41.0), (-118.0, 34.0), steps=200)
    points = heatmap.corridor_points([long_route])
    assert len(points) == heatmap.MAX_POINTS == 150


def test_corridor_points_include_lateral_offsets() -> None:
    """Each sample mile produces centre + both side points (Section 9)."""
    points = heatmap.corridor_points([SHORT_ROUTE])
    # ~55 miles -> samples at 0/25/50/55 miles, 3 offsets each.
    assert len(points) >= 9
    lats = {round(p["lat"], 2) for p in points}
    assert len(lats) > 1  # offsets spread points off the centre line


@responses.activate
def test_every_point_has_49_hourly_values() -> None:
    """The response carries hours=49 and 49 values per point."""
    mock_open_meteo()
    result = heatmap.build_heatmap([SHORT_ROUTE], load_lb=20_000)
    assert result["hours"] == 49
    assert result["start_time"].startswith("2026-12-06T00:00")
    assert result["points"]
    for point in result["points"]:
        assert len(point["intensity"]) == 49
        assert len(point["level"]) == 49


@responses.activate
def test_intensity_mapping_low_and_no_travel() -> None:
    """Wind 10 mph -> low (0.05, level 0); wind 60 -> no_travel (1.0, 4)."""
    mock_open_meteo(wind_speed_10m=10.0)
    result = heatmap.build_heatmap([SHORT_ROUTE], load_lb=20_000)
    assert {p["intensity"][0] for p in result["points"]} == {0.05}
    assert {p["level"][0] for p in result["points"]} == {0}

    cache.clear()
    mock_open_meteo(wind_speed_10m=60.0)
    result = heatmap.build_heatmap([SHORT_ROUTE], load_lb=20_000)
    assert {p["intensity"][0] for p in result["points"]} == {1.0}
    assert {p["level"][0] for p in result["points"]} == {4}


@responses.activate
def test_intensity_mapping_severe_from_rain() -> None:
    """Rain 0.6 in/hr -> severe -> intensity 0.80, level index 3."""
    mock_open_meteo(rain=0.6)
    result = heatmap.build_heatmap([SHORT_ROUTE], load_lb=20_000)
    assert {p["intensity"][0] for p in result["points"]} == {0.80}
    assert {p["level"][0] for p in result["points"]} == {3}


@responses.activate
def test_load_changes_classification() -> None:
    """Wind 50 mph: severe at 20,000 lb, No Travel above 30,000 lb."""
    mock_open_meteo(wind_speed_10m=50.0)
    light = heatmap.build_heatmap([SHORT_ROUTE], load_lb=20_000)
    assert {p["level"][0] for p in light["points"]} == {3}
    assert {p["intensity"][0] for p in light["points"]} == {0.80}

    heavy = heatmap.build_heatmap([SHORT_ROUTE], load_lb=35_000)
    assert {p["level"][0] for p in heavy["points"]} == {4}
    assert {p["intensity"][0] for p in heavy["points"]} == {1.0}


@responses.activate
def test_heatmap_api_returns_grid() -> None:
    """POST /api/heatmap/ returns the Section 9 response shape."""
    mock_open_meteo()
    client = APIClient()
    response = client.post(
        "/api/heatmap/",
        {"geometries": [SHORT_ROUTE], "load_lb": 42000},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["hours"] == 49
    assert response.data["points"]
    assert len(response.data["points"][0]["intensity"]) == 49


def test_heatmap_api_rejects_bad_load() -> None:
    """load_lb above 80,000 fails validation with {error, detail}."""
    client = APIClient()
    response = client.post(
        "/api/heatmap/",
        {"geometries": [SHORT_ROUTE], "load_lb": 90_000},
        format="json",
    )
    assert response.status_code == 400
    assert "error" in response.data and "detail" in response.data


def test_heatmap_api_rejects_empty_geometries() -> None:
    """An empty geometries list fails validation with {error, detail}."""
    client = APIClient()
    response = client.post(
        "/api/heatmap/", {"geometries": [], "load_lb": 1000}, format="json"
    )
    assert response.status_code == 400
    assert "error" in response.data and "detail" in response.data
