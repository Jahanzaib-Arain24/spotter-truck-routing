"""Weather sampling via Open-Meteo (SPOTTER_BUILD_GUIDE.md, Section 6).

For each checkpoint point, returns the forecast for the hour nearest the
truck's ETA (A10), with rain combined as rain + showers (A4) and all
values already in mph / inches per hour. Locations are de-duplicated,
batched (<= 50 coordinates per request), fetched in parallel, and cached
per rounded (lat, lng) for 30 minutes (Django LocMemCache, Section 3).
A failed forecast marks the point `weather_unavailable` - it is never
silently treated as Low risk.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import logging
import time

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
CUSTOMER_OPEN_METEO_URL = "https://customer-api.open-meteo.com/v1/forecast"
HOURLY_VARIABLES = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
BATCH_SIZE = 50  # max locations per Open-Meteo request (Section 6)
MAX_WORKERS = 5  # parallel chunk fetches (Section 6: 4-6)
CACHE_TTL_SECONDS = 1800  # 30 minutes (Section 6)
REQUEST_TIMEOUT_SECONDS = 10
ROUND_DECIMALS = 3  # cache/dedupe granularity for (lat, lng)
# Retry policy for a failed chunk fetch. The free endpoint's limits are
# counted per IP (600/min, 5,000/hour, 10,000/day), and a hosted backend
# shares its egress IP with many other tenants, so a 429 can arrive even
# when this app barely calls the API. A 429 therefore gets long waits to
# let the per-minute window reset; other failures get short waits.
MAX_ATTEMPTS = 3
RATE_LIMIT_DELAYS_SECONDS = (20, 40)  # waits before attempts 2 and 3 on HTTP 429
DEFAULT_DELAYS_SECONDS = (1, 3)  # waits before attempts 2 and 3 otherwise


def _location_key(lat: float, lng: float) -> tuple[float, float]:
    """Round a coordinate pair to the cache/dedupe granularity."""
    return (round(lat, ROUND_DECIMALS), round(lng, ROUND_DECIMALS))


def _parse_series(location: dict) -> dict | None:
    """Parse one Open-Meteo location object into aligned hourly series.

    Returns {"times": [aware datetimes], "wind": [...], "gust": [...],
    "rain": [...], "snow": [...]} with rain already combined (A4), or
    None when the payload has no usable hourly data. Null measurements
    count as 0.
    """
    hourly = location.get("hourly") or {}
    raw_times = hourly.get("time") or []
    if not raw_times:
        return None

    def series(name: str) -> list[float]:
        """Return one hourly variable as floats, nulls treated as 0."""
        return [float(v) if v is not None else 0.0 for v in hourly.get(name, [])]

    times = []
    for raw in raw_times:
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        times.append(parsed)
    rain = series("rain")
    showers = series("showers")
    return {
        "times": times,
        "wind": series("wind_speed_10m"),
        "gust": series("wind_gusts_10m"),
        "rain": [r + s for r, s in zip(rain, showers)],
        "snow": series("snowfall"),
    }


def _fetch_chunk(
    locations: list[tuple[float, float]], forecast_hours: int | None = None
) -> dict[tuple[float, float], dict]:
    """Fetch forecasts for one chunk of locations (single HTTP request).

    Retries with backoff on failure and logs every failed attempt with
    its HTTP status (or the network error), so an upstream outage or a
    rate limit is visible in the server logs instead of silently turning
    into `weather_unavailable` points. Returns {location_key: series};
    an empty dict means the whole chunk failed and its points must be
    marked weather_unavailable by the caller. With `forecast_hours` set,
    the request asks Open-Meteo for exactly that many forecast hours
    (used by the heatmap grid, Section 9) instead of the 7-day horizon.
    When OPEN_METEO_API_KEY is configured (paid plan), the dedicated
    customer endpoint is used and the key is sent as `apikey`.
    """
    params = {
        "latitude": ",".join(str(lat) for lat, _ in locations),
        "longitude": ",".join(str(lng) for _, lng in locations),
        "hourly": HOURLY_VARIABLES,
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "UTC",
    }
    if forecast_hours is not None:
        params["forecast_hours"] = forecast_hours
    else:
        params["forecast_days"] = 7
    api_key = getattr(settings, "OPEN_METEO_API_KEY", "")
    if api_key:
        url = CUSTOMER_OPEN_METEO_URL
        params["apikey"] = api_key
    else:
        url = OPEN_METEO_URL
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = requests.get(
                url, params=params, timeout=REQUEST_TIMEOUT_SECONDS
            )
        except requests.RequestException as exc:
            logger.warning(
                "Open-Meteo request failed (attempt %s/%s) for %s locations: %s",
                attempt + 1, MAX_ATTEMPTS, len(locations), exc,
            )
            if attempt + 1 < MAX_ATTEMPTS:
                time.sleep(DEFAULT_DELAYS_SECONDS[attempt])
            continue
        if response.status_code != 200:
            logger.warning(
                "Open-Meteo request failed with status %s (attempt %s/%s) "
                "for %s locations: %s",
                response.status_code, attempt + 1, MAX_ATTEMPTS,
                len(locations), response.text[:200],
            )
            if attempt + 1 < MAX_ATTEMPTS:
                delays = (
                    RATE_LIMIT_DELAYS_SECONDS
                    if response.status_code == 429
                    else DEFAULT_DELAYS_SECONDS
                )
                time.sleep(delays[attempt])
            continue
        payload = response.json()
        items = payload if isinstance(payload, list) else [payload]
        if len(items) != len(locations):
            logger.warning(
                "Open-Meteo returned %s locations for %s requested; "
                "treating the chunk as failed.",
                len(items), len(locations),
            )
            return {}
        series_by_key = {}
        for key, item in zip(locations, items):
            series = _parse_series(item)
            if series is not None:
                series_by_key[key] = series
        return series_by_key
    logger.error(
        "Open-Meteo chunk of %s locations failed after %s attempts; "
        "its points will be marked weather_unavailable.",
        len(locations), MAX_ATTEMPTS,
    )
    return {}



def _cache_key(key: tuple[float, float], forecast_hours: int | None) -> str:
    """Cache key for a location; the hourly grid uses its own namespace
    so a 49-hour series never collides with a 7-day series (Section 9).
    """
    base = f"weather:{key[0]:.{ROUND_DECIMALS}f},{key[1]:.{ROUND_DECIMALS}f}"
    return f"{base}:h{forecast_hours}" if forecast_hours is not None else base


def _load_series(
    keys: list[tuple[float, float]],
    forecast_hours: int | None = None,
) -> dict[tuple[float, float], dict]:
    """Resolve forecast series for location keys, cache first, then HTTP.

    Successful fetches are written to the 30-minute cache. Keys that
    cannot be resolved are simply absent from the result.
    """
    series_by_key: dict[tuple[float, float], dict] = {}
    missing: list[tuple[float, float]] = []
    for key in keys:
        cached = cache.get(_cache_key(key, forecast_hours))
        if cached is not None:
            series_by_key[key] = cached
        else:
            missing.append(key)
    if missing:
        chunks = [
            missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)
        ]
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            for chunk_result in pool.map(
                lambda chunk: _fetch_chunk(chunk, forecast_hours), chunks
            ):
                for key, series in chunk_result.items():
                    series_by_key[key] = series
                    cache.set(
                        _cache_key(key, forecast_hours),
                        series,
                        CACHE_TTL_SECONDS,
                    )
    return series_by_key


def _select_for_eta(series: dict, eta: datetime) -> dict:
    """Pick the forecast hour nearest `eta` from one location's series (A10)."""
    times = series["times"]
    extrapolated = eta > times[-1]
    if extrapolated:
        index = len(times) - 1
    else:
        index = min(range(len(times)), key=lambda i: abs(times[i] - eta))
    return {
        "wind_mph": series["wind"][index],
        "gust_mph": series["gust"][index],
        "rain_in_hr": series["rain"][index],
        "snow_in_hr": series["snow"][index],
        "forecast_time": times[index].isoformat(),
        "forecast_extrapolated": extrapolated,
        "weather_unavailable": False,
    }


def _unavailable() -> dict:
    """The result for a point whose forecast could not be obtained."""
    return {
        "wind_mph": None,
        "gust_mph": None,
        "rain_in_hr": None,
        "snow_in_hr": None,
        "forecast_time": None,
        "forecast_extrapolated": False,
        "weather_unavailable": True,
    }


def get_weather(points: list[dict]) -> list[dict]:
    """Return forecast results aligned with `points`.

    Each point is {"lat", "lng", "eta"} with a timezone-aware ETA. Each
    result has wind_mph, gust_mph, rain_in_hr, snow_in_hr, forecast_time,
    forecast_extrapolated and weather_unavailable (Section 6 shape).
    """
    keys = [_location_key(point["lat"], point["lng"]) for point in points]
    unique_keys = list(dict.fromkeys(keys))  # de-duplicated, order-stable
    series_by_key = _load_series(unique_keys)
    results = []
    for point, key in zip(points, keys):
        series = series_by_key.get(key)
        if series is None:
            results.append(_unavailable())
        else:
            results.append(_select_for_eta(series, point["eta"]))
    return results


def get_forecast_grid(
    points: list[dict], hours: int = 49
) -> tuple[str, list[dict | None]]:
    """Return a full hourly forecast grid for `points` (Section 9).

    Used by the heatmap: one batched fetch (chunked like get_weather)
    asking Open-Meteo for exactly `hours` forecast hours. Returns
    (start_time_iso, series_list) where series_list is aligned with
    `points`; each entry is {"times", "wind", "rain", "snow"} truncated
    to `hours`, or None when that point's forecast could not be loaded.
    `start_time_iso` is the first forecast hour of the first available
    series (the current hour, UTC); when every fetch fails it falls back
    to the current hour so the caller can still label the slider (A12).
    """
    keys = [_location_key(point["lat"], point["lng"]) for point in points]
    unique_keys = list(dict.fromkeys(keys))  # de-duplicated, order-stable
    series_by_key = _load_series(unique_keys, forecast_hours=hours)

    start_time: str | None = None
    grid: list[dict | None] = []
    for key in keys:
        series = series_by_key.get(key)
        if series is None:
            grid.append(None)
            continue
        if start_time is None:
            start_time = series["times"][0].isoformat()
        grid.append(
            {
                "times": series["times"][:hours],
                "wind": series["wind"][:hours],
                "rain": series["rain"][:hours],
                "snow": series["snow"][:hours],
            }
        )
    if start_time is None:
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        start_time = now.isoformat()
    return start_time, grid
