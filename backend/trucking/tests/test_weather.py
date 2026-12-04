"""Phase 4 tests for services/weather.py (guide Sections 6, 12; A4, A10).

Open-Meteo is mocked with `responses`. Covered: nearest-hour selection by
ETA, the extrapolation flag (A10), multi-location ordering, batching of
>50 locations, the 30-minute cache, rain = rain + showers (A4), location
de-duplication, and per-point failure -> weather_unavailable.
"""

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
import responses
from django.core.cache import cache

from trucking.services import weather

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
START = datetime(2026, 12, 6, 0, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def clear_cache() -> None:
    """Weather forecasts are cached for 30 minutes; isolate every test."""
    cache.clear()
    yield
    cache.clear()


def location_json(hours: int = 48, wind_by_hour: bool = False, **overrides) -> dict:
    """Build one Open-Meteo location object with constant hourly values.

    With wind_by_hour=True the wind value equals the hour index, so tests
    can tell exactly which forecast hour was selected.
    """
    times = [
        (START + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)
    ]
    hourly = {
        "time": times,
        "wind_speed_10m": [float(i) if wind_by_hour else 10.0 for i in range(hours)],
        "wind_gusts_10m": [15.0] * hours,
        "rain": [0.0] * hours,
        "showers": [0.0] * hours,
        "snowfall": [0.0] * hours,
    }
    for key, value in overrides.items():
        hourly[key] = [value] * hours
    return {"hourly": hourly}


def point(lat: float, lng: float, eta: datetime) -> dict:
    """Build one weather request point."""
    return {"lat": lat, "lng": lng, "eta": eta}


def eta(hour: int, minute: int = 0, day: int = 6) -> datetime:
    """An ETA on 2026-12-<day> at the given UTC time."""
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


@responses.activate
def test_nearest_hour_is_picked_for_eta() -> None:
    """ETA 13:40 is nearer to the 14:00 forecast than to 13:00 (A10)."""
    responses.add(
        responses.GET, FORECAST_URL, json=location_json(wind_by_hour=True), status=200
    )
    (result,) = weather.get_weather([point(41.88, -87.63, eta(13, 40))])
    assert result["wind_mph"] == 14.0
    assert result["forecast_time"].startswith("2026-12-06T14:00")
    assert result["forecast_extrapolated"] is False
    assert result["weather_unavailable"] is False


@responses.activate
def test_eta_before_midpoint_picks_earlier_hour() -> None:
    """ETA 13:20 is nearer to 13:00 than to 14:00."""
    responses.add(
        responses.GET, FORECAST_URL, json=location_json(wind_by_hour=True), status=200
    )
    (result,) = weather.get_weather([point(41.88, -87.63, eta(13, 20))])
    assert result["wind_mph"] == 13.0


@responses.activate
def test_eta_beyond_horizon_uses_last_hour_and_flags() -> None:
    """A10: beyond the forecast, use the last hour + extrapolated flag."""
    responses.add(
        responses.GET,
        FORECAST_URL,
        json=location_json(hours=24, wind_by_hour=True),
        status=200,
    )
    (result,) = weather.get_weather([point(41.88, -87.63, eta(10, day=8))])
    assert result["wind_mph"] == 23.0  # last available hour (23:00 on day 6)
    assert result["forecast_extrapolated"] is True


@responses.activate
def test_rain_measure_is_rain_plus_showers() -> None:
    """A4: rain_in_hr combines the rain and showers series."""
    responses.add(
        responses.GET,
        FORECAST_URL,
        json=location_json(rain=0.10, showers=0.05),
        status=200,
    )
    (result,) = weather.get_weather([point(41.88, -87.63, eta(6))])
    assert result["rain_in_hr"] == pytest.approx(0.15)
    assert result["gust_mph"] == 15.0
    assert result["snow_in_hr"] == 0.0


@responses.activate
def test_multi_location_response_keeps_order() -> None:
    """Two locations in one response map back to the right points."""
    responses.add(
        responses.GET,
        FORECAST_URL,
        json=[location_json(wind_speed_10m=5.0), location_json(wind_speed_10m=50.0)],
        status=200,
    )
    results = weather.get_weather(
        [point(41.88, -87.63, eta(6)), point(39.74, -104.99, eta(6))]
    )
    assert [r["wind_mph"] for r in results] == [5.0, 50.0]


@responses.activate
def test_locations_are_batched_at_fifty() -> None:
    """60 unique locations produce exactly 2 Open-Meteo requests."""

    def callback(request):
        """Return one location object per requested coordinate pair."""
        query = parse_qs(urlparse(request.url).query)
        count = len(query["latitude"][0].split(","))
        body = json.dumps([location_json(hours=2) for _ in range(count)])
        return 200, {}, body

    responses.add_callback(responses.GET, FORECAST_URL, callback)
    points = [point(40.0 + i * 0.01, -87.0, eta(6)) for i in range(60)]
    results = weather.get_weather(points)
    assert len(responses.calls) == 2
    assert all(r["weather_unavailable"] is False for r in results)


@responses.activate
def test_duplicate_locations_share_one_request() -> None:
    """Points at the same rounded location are de-duplicated (Section 6)."""
    responses.add(responses.GET, FORECAST_URL, json=location_json(), status=200)
    results = weather.get_weather(
        [point(41.8801, -87.6301, eta(6)), point(41.8802, -87.6302, eta(9))]
    )
    assert len(responses.calls) == 1
    assert all(r["weather_unavailable"] is False for r in results)


@responses.activate
def test_cache_hit_avoids_second_http_call() -> None:
    """A repeated lookup within the TTL is served from cache."""
    responses.add(responses.GET, FORECAST_URL, json=location_json(), status=200)
    weather.get_weather([point(41.88, -87.63, eta(6))])
    weather.get_weather([point(41.88, -87.63, eta(7))])
    assert len(responses.calls) == 1


@responses.activate
def test_failure_marks_weather_unavailable() -> None:
    """A failed forecast marks the point unavailable, never silently Low."""
    responses.add(responses.GET, FORECAST_URL, json={}, status=500)
    (result,) = weather.get_weather([point(41.88, -87.63, eta(6))])
    assert result["weather_unavailable"] is True
    assert result["wind_mph"] is None
    assert result["rain_in_hr"] is None
    assert result["forecast_time"] is None


@responses.activate
def test_rate_limit_retries_with_backoff_and_recovers(monkeypatch) -> None:
    """A 429 is retried after a wait, and the retry's data is used."""
    monkeypatch.setattr(weather, "RATE_LIMIT_DELAYS_SECONDS", (0, 0))
    monkeypatch.setattr(weather, "DEFAULT_DELAYS_SECONDS", (0, 0))
    responses.add(responses.GET, FORECAST_URL, json={"error": True}, status=429)
    responses.add(responses.GET, FORECAST_URL, json=location_json(), status=200)
    (result,) = weather.get_weather([point(41.88, -87.63, eta(6))])
    assert result["weather_unavailable"] is False
    assert len(responses.calls) == 2


@responses.activate
def test_customer_endpoint_and_key_used_when_configured(monkeypatch) -> None:
    """With OPEN_METEO_API_KEY set, requests use the customer endpoint."""
    from django.conf import settings as django_settings

    monkeypatch.setattr(
        django_settings, "OPEN_METEO_API_KEY", "test-key", raising=False
    )
    customer_url = "https://customer-api.open-meteo.com/v1/forecast"
    responses.add(responses.GET, customer_url, json=location_json(), status=200)
    (result,) = weather.get_weather([point(41.88, -87.63, eta(6))])
    assert result["weather_unavailable"] is False
    query = parse_qs(urlparse(responses.calls[0].request.url).query)
    assert query["apikey"] == ["test-key"]
