"""Phase 2 tests for services/geo.py (SPOTTER_BUILD_GUIDE.md, Section 12).

Pure geometry helpers: haversine distance in miles, cumulative distances
along a polyline, linear interpolation at a target distance, and
Douglas-Peucker simplification for API responses (Section 8).
"""

import math

import pytest

from trucking.services import geo


def test_haversine_same_point_is_zero() -> None:
    """Distance from a point to itself is 0 miles."""
    assert geo.haversine_miles(40.0, -87.0, 40.0, -87.0) == 0.0


def test_haversine_one_degree_on_equator() -> None:
    """One degree of longitude on the equator is about 69.09 miles."""
    distance = geo.haversine_miles(0.0, 0.0, 0.0, 1.0)
    assert distance == pytest.approx(69.09, rel=0.01)


def test_haversine_new_york_to_los_angeles() -> None:
    """Great-circle NYC to LA is roughly 2,445 miles."""
    distance = geo.haversine_miles(40.7128, -74.0060, 34.0522, -118.2437)
    assert 2400 < distance < 2500


def test_cumulative_miles_for_polyline() -> None:
    """Cumulative distances start at 0 and grow vertex by vertex."""
    coordinates = [[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]]  # [lng, lat]
    cumulative = geo.cumulative_miles_for(coordinates)
    assert cumulative[0] == 0.0
    assert cumulative[1] == pytest.approx(69.09, rel=0.01)
    assert cumulative[2] == pytest.approx(138.19, rel=0.01)


def test_cumulative_miles_for_single_point() -> None:
    """A single-vertex polyline has cumulative distance [0]."""
    assert geo.cumulative_miles_for([[3.0, 4.0]]) == [0.0]


def test_interpolate_at_endpoints_and_midpoint() -> None:
    """Interpolation returns exact values at vertices, linear between."""
    cumulative = [0.0, 10.0, 20.0]
    values = [0.0, 600.0, 1200.0]
    assert geo.interpolate_at(cumulative, values, 0.0) == 0.0
    assert geo.interpolate_at(cumulative, values, 10.0) == 600.0
    assert geo.interpolate_at(cumulative, values, 15.0) == 900.0
    assert geo.interpolate_at(cumulative, values, 20.0) == 1200.0


def test_interpolate_at_clamps_out_of_range() -> None:
    """Targets outside the range clamp to the first/last value."""
    cumulative = [0.0, 10.0]
    values = [100.0, 200.0]
    assert geo.interpolate_at(cumulative, values, -5.0) == 100.0
    assert geo.interpolate_at(cumulative, values, 99.0) == 200.0


def test_point_at_distance_endpoints_and_midpoint() -> None:
    """Point interpolation along a straight two-vertex line."""
    coordinates = [[0.0, 0.0], [2.0, 0.0]]
    cumulative = [0.0, 20.0]
    assert geo.point_at_distance(coordinates, cumulative, 0.0) == (0.0, 0.0)
    assert geo.point_at_distance(coordinates, cumulative, 20.0) == (2.0, 0.0)
    lng, lat = geo.point_at_distance(coordinates, cumulative, 10.0)
    assert lng == pytest.approx(1.0)
    assert lat == pytest.approx(0.0)


def test_simplify_straight_line_collapses_to_endpoints() -> None:
    """Collinear points carry no shape information and are dropped."""
    coordinates = [[i * 0.1, 0.0] for i in range(101)]
    simplified = geo.simplify_coordinates(coordinates)
    assert simplified == [coordinates[0], coordinates[-1]]


def test_simplify_keeps_endpoints_and_shape() -> None:
    """A zigzag keeps its corner points and always keeps the endpoints."""
    coordinates = [[0.0, 0.0], [1.0, 1.0], [2.0, 0.0], [3.0, 1.0], [4.0, 0.0]]
    simplified = geo.simplify_coordinates(coordinates, tolerance=0.01)
    assert simplified[0] == coordinates[0]
    assert simplified[-1] == coordinates[-1]
    assert len(simplified) == len(coordinates)


def test_simplify_respects_max_points() -> None:
    """A long wiggly line is simplified down to at most max_points."""
    coordinates = [
        [i * 0.01, math.sin(i * 0.3)] for i in range(3000)
    ]
    simplified = geo.simplify_coordinates(coordinates, max_points=1500)
    assert len(simplified) <= 1500
    assert simplified[0] == coordinates[0]
    assert simplified[-1] == coordinates[-1]
