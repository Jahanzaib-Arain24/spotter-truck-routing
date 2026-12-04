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


# --- NWS fallback (api.weather.gov) -------------------------------------
# When Open-Meteo cannot serve a point at all (e.g. its per-IP daily
# quota is exhausted on a shared host), the point is retried against the
# US National Weather Service. Open-Meteo stays primary: the fallback
# must stay silent whenever the primary answers.

NWS_POINTS_URL = "https://api.weather.gov/points/41.8800,-87.6300"
NWS_GRID_URL = "https://api.weather.gov/gridpoints/LOT/76,73"


def fail_open_meteo(monkeypatch) -> None:
    """Make every Open-Meteo attempt fail fast (no backoff sleeps)."""
    monkeypatch.setattr(weather, "RATE_LIMIT_DELAYS_SECONDS", (0, 0))
    monkeypatch.setattr(weather, "DEFAULT_DELAYS_SECONDS", (0, 0))
    responses.add_callback(
        responses.GET, FORECAST_URL, lambda request: (500, {}, "{}")
    )


def nws_grid_json(
    hours: int = 72,
    wind_kmh: float = 16.0934,
    gust_kmh: float = 32.1869,
    qpf_mm: float = 0.0,
    snow_mm: float = 0.0,
    snow_hours: tuple = (),
) -> dict:
    """Build one NWS grid-data payload with constant hourly values.

    Defaults convert to exactly 10 mph wind and 20 mph gusts. Snowfall
    is only emitted for `snow_hours` (hour indexes from START).
    """

    def values(value: float, only_hours: set | None = None) -> list:
        """Hourly validTime/value entries, optionally for given hours."""
        entries = []
        for i in range(hours):
            if only_hours is not None and i not in only_hours:
                continue
            start = (START + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
            entries.append({"validTime": f"{start}/PT1H", "value": value})
        return entries

    return {
        "properties": {
            "windSpeed": {"uom": "wmoUnit:km_h-1", "values": values(wind_kmh)},
            "windGust": {"uom": "wmoUnit:km_h-1", "values": values(gust_kmh)},
            "quantitativePrecipitation": {
                "uom": "wmoUnit:mm",
                "values": values(qpf_mm),
            },
            "snowfallAmount": {
                "uom": "wmoUnit:mm",
                "values": values(snow_mm, only_hours=set(snow_hours)),
            },
        }
    }


def mock_nws(monkeypatch, grid: dict | None, points_status: int = 200) -> None:
    """Pin the clock to START and register the NWS endpoints."""
    monkeypatch.setattr(weather, "_utcnow", lambda: START)
    body = (
        {"properties": {"forecastGridData": NWS_GRID_URL}}
        if points_status == 200
        else {}
    )
    responses.add(responses.GET, NWS_POINTS_URL, json=body, status=points_status)
    if grid is not None:
        responses.add(responses.GET, NWS_GRID_URL, json=grid, status=200)


@responses.activate
def test_nws_fallback_supplies_weather_when_open_meteo_fails(monkeypatch) -> None:
    """Open-Meteo down -> NWS values, converted from km/h and mm."""
    fail_open_meteo(monkeypatch)
    mock_nws(monkeypatch, nws_grid_json(qpf_mm=2.54))
    (result,) = weather.get_weather([point(41.88, -87.63, eta(14))])
    assert result["weather_unavailable"] is False
    assert result["wind_mph"] == pytest.approx(10.0, abs=0.01)
    assert result["gust_mph"] == pytest.approx(20.0, abs=0.01)
    assert result["rain_in_hr"] == pytest.approx(0.1)
    assert result["snow_in_hr"] == 0.0
    assert result["forecast_time"].startswith("2026-12-06T14:00")


@responses.activate
def test_nws_snow_hour_counts_as_snow_not_rain(monkeypatch) -> None:
    """An hour with snowfall reports snow; its QPF is not double-counted."""
    fail_open_meteo(monkeypatch)
    mock_nws(monkeypatch, nws_grid_json(qpf_mm=2.54, snow_mm=12.7, snow_hours=(14,)))
    snowy, rainy = weather.get_weather(
        [point(41.88, -87.63, eta(14)), point(41.88, -87.63, eta(13))]
    )
    assert snowy["snow_in_hr"] == pytest.approx(0.5)
    assert snowy["rain_in_hr"] == 0.0
    assert rainy["rain_in_hr"] == pytest.approx(0.1)
    assert rainy["snow_in_hr"] == 0.0


@responses.activate
def test_nws_outside_coverage_stays_unavailable(monkeypatch) -> None:
    """A point outside the US (NWS 404) stays weather_unavailable."""
    fail_open_meteo(monkeypatch)
    mock_nws(monkeypatch, None, points_status=404)
    (result,) = weather.get_weather([point(41.88, -87.63, eta(14))])
    assert result["weather_unavailable"] is True
    assert result["wind_mph"] is None


@responses.activate
def test_nws_not_called_when_open_meteo_answers() -> None:
    """The fallback stays silent while the primary source is healthy."""
    responses.add(responses.GET, FORECAST_URL, json=location_json(), status=200)
    responses.add(
        responses.GET,
        NWS_POINTS_URL,
        json={"properties": {"forecastGridData": NWS_GRID_URL}},
        status=200,
    )
    (result,) = weather.get_weather([point(41.88, -87.63, eta(6))])
    assert result["weather_unavailable"] is False
    assert not any(
        "api.weather.gov" in call.request.url for call in responses.calls
    )


@responses.activate
def test_forecast_grid_falls_back_to_nws(monkeypatch) -> None:
    """The heatmap grid is also served by the fallback (49 hours)."""
    fail_open_meteo(monkeypatch)
    mock_nws(monkeypatch, nws_grid_json())
    start_time, grid = weather.get_forecast_grid(
        [{"lat": 41.88, "lng": -87.63}], hours=49
    )
    assert start_time.startswith("2026-12-06T00:00")
    assert grid[0] is not None
    assert len(grid[0]["wind"]) == 49
    assert grid[0]["wind"][14] == pytest.approx(10.0, abs=0.01)
