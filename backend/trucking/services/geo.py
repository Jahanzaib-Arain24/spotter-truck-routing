"""Pure geometry helpers (SPOTTER_BUILD_GUIDE.md, Sections 6 and 12).

No Django imports, no network. Coordinates are GeoJSON-style [lng, lat]
pairs throughout, matching the routing providers' output.
"""

import math

EARTH_RADIUS_MILES = 3958.8

# Default Douglas-Peucker tolerance in degrees (~55 m) and the response
# geometry cap from Section 8.
_DEFAULT_TOLERANCE_DEG = 0.0005
_MAX_TOLERANCE_DEG = 0.05


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in miles between two lat/lng points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def cumulative_miles_for(coordinates: list[list[float]]) -> list[float]:
    """Cumulative haversine miles at each vertex, starting at 0.

    The result is aligned with `coordinates` (same length). Used when a
    routing provider returns geometry without distance annotations.
    """
    cumulative = [0.0]
    for previous, current in zip(coordinates, coordinates[1:]):
        step = haversine_miles(previous[1], previous[0], current[1], current[0])
        cumulative.append(cumulative[-1] + step)
    return cumulative


def interpolate_at(cumulative: list[float], values: list[float], target: float) -> float:
    """Linearly interpolate `values` (aligned with `cumulative`) at `target`.

    Targets outside the cumulative range clamp to the first/last value.
    """
    if target <= cumulative[0]:
        return values[0]
    if target >= cumulative[-1]:
        return values[-1]
    for index in range(1, len(cumulative)):
        if cumulative[index] >= target:
            start, end = cumulative[index - 1], cumulative[index]
            if end == start:
                return values[index]
            fraction = (target - start) / (end - start)
            return values[index - 1] + fraction * (values[index] - values[index - 1])
    return values[-1]  # pragma: no cover - unreachable given the clamps above


def point_at_distance(
    coordinates: list[list[float]], cumulative: list[float], target_miles: float
) -> tuple[float, float]:
    """Interpolate the (lng, lat) point at `target_miles` along a polyline."""
    lng = interpolate_at(cumulative, [point[0] for point in coordinates], target_miles)
    lat = interpolate_at(cumulative, [point[1] for point in coordinates], target_miles)
    return lng, lat


def _douglas_peucker(
    coordinates: list[list[float]], tolerance: float
) -> list[list[float]]:
    """Classic Douglas-Peucker simplification with an iterative stack.

    Point-to-segment distances are computed inline and compared squared
    (against tolerance**2): with thousands of vertices, a per-point
    helper call dominated the runtime (Phase 9 profiling, ~0.6M calls
    for one cross-country route). Squared comparison preserves both the
    argmax and the `> tolerance` split test, so the kept set is
    identical to the direct implementation.
    """
    if len(coordinates) <= 2:
        return list(coordinates)
    tolerance_sq = tolerance * tolerance
    keep = [False] * len(coordinates)
    keep[0] = keep[-1] = True
    stack = [(0, len(coordinates) - 1)]
    while stack:
        start, end = stack.pop()
        if end <= start + 1:
            continue
        start_x, start_y = coordinates[start]
        end_x, end_y = coordinates[end]
        seg_dx = end_x - start_x
        seg_dy = end_y - start_y
        length_sq = seg_dx * seg_dx + seg_dy * seg_dy
        farthest_index = -1
        farthest_sq = tolerance_sq  # a point must beat the tolerance to split
        for index in range(start + 1, end):
            point_x, point_y = coordinates[index]
            if length_sq == 0:
                rel_x = point_x - start_x
                rel_y = point_y - start_y
            else:
                t = (
                    (point_x - start_x) * seg_dx + (point_y - start_y) * seg_dy
                ) / length_sq
                if t < 0.0:
                    t = 0.0
                elif t > 1.0:
                    t = 1.0
                rel_x = point_x - (start_x + t * seg_dx)
                rel_y = point_y - (start_y + t * seg_dy)
            dist_sq = rel_x * rel_x + rel_y * rel_y
            if dist_sq > farthest_sq:
                farthest_sq = dist_sq
                farthest_index = index
        if farthest_index >= 0:
            keep[farthest_index] = True
            stack.append((start, farthest_index))
            stack.append((farthest_index, end))
    return [point for point, kept in zip(coordinates, keep) if kept]


def simplify_coordinates(
    coordinates: list[list[float]],
    tolerance: float = _DEFAULT_TOLERANCE_DEG,
    max_points: int = 1500,
) -> list[list[float]]:
    """Simplify a polyline for API responses (Section 8: <= ~1500 points).

    Runs Douglas-Peucker with `tolerance` (degrees); if the result still
    exceeds `max_points`, the tolerance is doubled and the simplification
    retried until the cap is met. Endpoints are always preserved.
    """
    if len(coordinates) <= max_points and len(coordinates) <= 2:
        return list(coordinates)
    simplified = _douglas_peucker(coordinates, tolerance)
    while len(simplified) > max_points and tolerance < _MAX_TOLERANCE_DEG:
        tolerance *= 2
        simplified = _douglas_peucker(coordinates, tolerance)
    return simplified
