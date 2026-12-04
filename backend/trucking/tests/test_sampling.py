"""Phase 2 tests for services/sampling.py (guide Sections 6, 12; A5, A8, A10).

Uses a synthetic straight 100-mile route with known cumulative durations
(10 minutes per 10 miles, i.e. a steady 60 mph) so checkpoint miles, owned
miles (A5) and ETAs (A10) can be asserted exactly.
"""

from datetime import datetime, timedelta, timezone

import pytest

from trucking.services import sampling

DEPARTURE = datetime(2026, 12, 6, 8, 0, tzinfo=timezone.utc)


def make_route(total_miles: float = 100.0, segment_miles: float = 10.0) -> dict:
    """Build a synthetic route dict in the normalized Section 6 shape."""
    steps = int(total_miles / segment_miles)
    coordinates = [[i * 0.145, 0.0] for i in range(steps + 1)]  # [lng, lat]
    return {
        "id": "route-1",
        "summary": "synthetic",
        "distance_mi": total_miles,
        "duration_min": total_miles,  # 60 mph -> 1 minute per mile
        "coordinates": coordinates,
        "cumulative_miles": [i * segment_miles for i in range(steps + 1)],
        "cumulative_seconds": [i * segment_miles * 60 for i in range(steps + 1)],
    }


@pytest.mark.parametrize(
    "interval,expected_miles",
    [
        (10, [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]),
        (25, [0, 25, 50, 75, 100]),
        (50, [0, 50, 100]),
    ],
)
def test_checkpoint_miles_for_each_interval(interval: int, expected_miles: list) -> None:
    """Checkpoints sit at mile 0, every interval, and the destination."""
    checkpoints = sampling.sample_checkpoints(make_route(), interval, DEPARTURE)
    assert [cp["mile"] for cp in checkpoints] == expected_miles


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_owned_miles_sum_to_total_distance(interval: int) -> None:
    """A5: the owned stretches tile the whole route exactly once."""
    checkpoints = sampling.sample_checkpoints(make_route(), interval, DEPARTURE)
    assert sum(cp["owned_miles"] for cp in checkpoints) == pytest.approx(100.0)


def test_owned_miles_for_interval_25() -> None:
    """A5: end checkpoints own half-gaps, middle ones a full interval."""
    checkpoints = sampling.sample_checkpoints(make_route(), 25, DEPARTURE)
    assert [cp["owned_miles"] for cp in checkpoints] == [12.5, 25.0, 25.0, 25.0, 12.5]


def test_eta_is_departure_plus_interpolated_seconds() -> None:
    """A10: ETA at mile 50 is departure + 3,000 s at a steady 60 mph."""
    checkpoints = sampling.sample_checkpoints(make_route(), 25, DEPARTURE)
    by_mile = {cp["mile"]: cp for cp in checkpoints}
    assert by_mile[50]["eta"] == DEPARTURE + timedelta(seconds=3000)
    assert by_mile[0]["eta"] == DEPARTURE
    assert by_mile[100]["eta"] == DEPARTURE + timedelta(seconds=6000)


def test_checkpoint_position_is_interpolated() -> None:
    """Mile 25 lies halfway between the vertices at miles 20 and 30."""
    checkpoints = sampling.sample_checkpoints(make_route(), 25, DEPARTURE)
    by_mile = {cp["mile"]: cp for cp in checkpoints}
    # Vertices: mile 20 -> lng 0.29, mile 30 -> lng 0.435 (0.145 per 10 mi).
    assert by_mile[25]["lng"] == pytest.approx((0.29 + 0.435) / 2)
    assert by_mile[25]["lat"] == pytest.approx(0.0)


def test_destination_included_without_duplicates() -> None:
    """When the interval divides the route, no duplicate destination."""
    checkpoints = sampling.sample_checkpoints(make_route(), 50, DEPARTURE)
    miles = [cp["mile"] for cp in checkpoints]
    assert miles[-1] == 100
    assert len(miles) == len(set(miles))


def test_short_route_gives_origin_and_destination_only() -> None:
    """A route shorter than the interval still yields both endpoints."""
    route = make_route(total_miles=10.0, segment_miles=10.0)
    checkpoints = sampling.sample_checkpoints(route, 25, DEPARTURE)
    assert [cp["mile"] for cp in checkpoints] == [0, 10]
    assert sum(cp["owned_miles"] for cp in checkpoints) == pytest.approx(10.0)


def test_non_divisible_route_appends_destination() -> None:
    """A 90-mile route at 25-mile intervals ends ...50, 75, 90."""
    route = make_route(total_miles=90.0, segment_miles=10.0)
    checkpoints = sampling.sample_checkpoints(route, 25, DEPARTURE)
    assert [cp["mile"] for cp in checkpoints] == [0, 25, 50, 75, 90]


def test_long_route_over_1000_miles() -> None:
    """Section 16 QA: a 1,200-mile route samples correctly at 50 and 10 mi."""
    route = make_route(total_miles=1200.0, segment_miles=10.0)
    at_50 = sampling.sample_checkpoints(route, 50, DEPARTURE)
    assert [cp["mile"] for cp in at_50] == [i * 50 for i in range(25)]  # 0..1200
    assert sum(cp["owned_miles"] for cp in at_50) == pytest.approx(1200.0)
    at_10 = sampling.sample_checkpoints(route, 10, DEPARTURE)
    assert len(at_10) == 121
    assert at_10[-1]["mile"] == 1200
    assert at_10[-1]["eta"] == DEPARTURE + timedelta(seconds=1200 * 60)
