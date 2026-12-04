"""Corridor weather heatmap grid (SPOTTER_BUILD_GUIDE.md, Section 9).

Builds sample points along every route (every ~25 miles, plus lateral
offsets of 0 / +12 / -12 miles perpendicular to the direction of
travel), de-duplicates them and caps the total at ~150. One batched
Open-Meteo fetch (via services.weather) returns 49 hourly forecasts per
point; the risk for every point and hour is classified on the server
with the same risk.classify() used for checkpoints and the user's load,
then mapped to a heat intensity. The frontend slider is therefore 100%
client-side: all 49 hours arrive in a single response.

Route-data choice (Section 8 allows either): the frontend POSTs the
simplified route geometries it already received from /api/analyze/, so
the backend stays stateless and needs no analysis cache key. Points
whose forecast could not be loaded get intensity 0.0 and level index
-1 (unknown) - they are never silently classified as Low.
"""

import math

from . import risk, weather
from .geo import cumulative_miles_for, point_at_distance

FORECAST_HOURS = 49  # slider covers hours 0..48 (Section 9, A12)
SPACING_MILES = 25.0  # corridor sample spacing along each route
LATERAL_OFFSETS_MILES = (0.0, 12.0, -12.0)  # centre line + both sides
MAX_POINTS = 150  # hard cap on corridor points (Section 9)
_MILES_PER_DEGREE = 69.0  # equirectangular approximation for offsets

# Section 9 intensity mapping per risk level.
INTENSITY_BY_LEVEL = {
    "low": 0.05,
    "moderate": 0.30,
    "high": 0.55,
    "severe": 0.80,
    "no_travel": 1.0,
}
UNKNOWN_LEVEL_INDEX = -1
UNKNOWN_INTENSITY = 0.0


class HeatmapError(Exception):
    """Raised for unusable heatmap inputs; the API maps it to HTTP 400."""


def _offset_point(
    lat: float, lng: float, dir_lat: float, dir_lng: float, offset_miles: float
) -> tuple[float, float]:
    """Move (lat, lng) perpendicular to the travel direction by miles.

    (dir_lat, dir_lng) is the local direction of travel in degrees,
    already longitude-scaled by the caller. A zero offset (or a
    degenerate direction) returns the point unchanged.
    """
    if offset_miles == 0:
        return lat, lng
    length = math.hypot(dir_lat, dir_lng)
    if length == 0:
        return lat, lng
    # Perpendicular of (dir_lat, dir_lng) is (-dir_lng, dir_lat).
    perp_lat = -dir_lng / length
    perp_lng = dir_lat / length
    new_lat = lat + perp_lat * offset_miles / _MILES_PER_DEGREE
    cos_lat = max(math.cos(math.radians(lat)), 0.01)
    new_lng = lng + perp_lng * offset_miles / (_MILES_PER_DEGREE * cos_lat)
    return new_lat, new_lng


def _route_corridor_points(coordinates: list[list[float]]) -> list[tuple[float, float]]:
    """(lat, lng) corridor points for one route geometry ([lng, lat] pairs)."""
    cumulative = cumulative_miles_for(coordinates)
    total = cumulative[-1]
    targets = []
    mile = 0.0
    while mile < total:
        targets.append(mile)
        mile += SPACING_MILES
    targets.append(total)

    points: list[tuple[float, float]] = []
    for target in targets:
        lng, lat = point_at_distance(coordinates, cumulative, target)
        # Direction of travel from a small window around the target.
        back = point_at_distance(coordinates, cumulative, max(0.0, target - 2.0))
        ahead = point_at_distance(
            coordinates, cumulative, min(total, target + 2.0)
        )
        cos_lat = max(math.cos(math.radians(lat)), 0.01)
        dir_lat = ahead[1] - back[1]
        dir_lng = (ahead[0] - back[0]) * cos_lat
        for offset in LATERAL_OFFSETS_MILES:
            points.append(_offset_point(lat, lng, dir_lat, dir_lng, offset))
    return points


def corridor_points(
    geometries: list[list[list[float]]],
) -> list[dict]:
    """De-duplicated, capped corridor points for all route geometries.

    Geometries are GeoJSON-style coordinate lists ([lng, lat] pairs) as
    returned by /api/analyze/. Returns [{"lat", "lng"}, ...] with at
    most MAX_POINTS entries; when over the cap, points are thinned
    evenly so the whole corridor stays covered (Section 9).
    """
    seen: set[tuple[float, float]] = set()
    points: list[dict] = []
    for coordinates in geometries:
        if len(coordinates) < 2:
            raise HeatmapError("Each route geometry needs at least 2 points.")
        for lat, lng in _route_corridor_points(coordinates):
            key = (round(lat, 3), round(lng, 3))
            if key in seen:
                continue
            seen.add(key)
            points.append({"lat": lat, "lng": lng})
    if len(points) > MAX_POINTS:
        step = len(points) / MAX_POINTS
        points = [points[int(i * step)] for i in range(MAX_POINTS)]
    return points


def build_heatmap(geometries: list[list[list[float]]], load_lb: float) -> dict:
    """Return the Section 9 heatmap response for the given geometries.

    {start_time, hours: 49, points: [{lat, lng, intensity: [49],
    level: [49]}]} where level holds indexes into risk.LEVELS
    (0=low ... 4=no_travel) and -1 for an unavailable forecast.
    """
    points = corridor_points(geometries)
    start_time, grid = weather.get_forecast_grid(points, hours=FORECAST_HOURS)

    response_points = []
    for point, series in zip(points, grid):
        intensities: list[float] = []
        levels: list[int] = []
        for hour in range(FORECAST_HOURS):
            if series is None or hour >= len(series["wind"]):
                intensities.append(UNKNOWN_INTENSITY)
                levels.append(UNKNOWN_LEVEL_INDEX)
                continue
            result = risk.classify(
                series["wind"][hour],
                series["rain"][hour],
                series["snow"][hour],
                load_lb,
            )
            levels.append(risk.LEVELS.index(result["level"]))
            intensities.append(INTENSITY_BY_LEVEL[result["level"]])
        response_points.append(
            {
                "lat": round(point["lat"], 5),
                "lng": round(point["lng"], 5),
                "intensity": intensities,
                "level": levels,
            }
        )
    return {
        "start_time": start_time,
        "hours": FORECAST_HOURS,
        "points": response_points,
    }
