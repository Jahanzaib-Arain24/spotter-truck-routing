"""Phase 5 tests for services/recommend.py (guide Section 7; A5-A7).

Ranking order (A7): fewest No Travel miles, then fewest Severe miles,
then fewest High miles, then lowest mile-weighted average risk (A6),
then shortest duration. Sort must be stable for exact ties.
"""

import pytest

from trucking.services import recommend
from trucking.services.risk import SCORES


def make_route(route_id: str, duration_min: float, specs: list[tuple[str, float]]) -> dict:
    """Build a route dict from (level, owned_miles) checkpoint specs."""
    checkpoints = [
        {"owned_miles": owned, "level": level, "score": SCORES[level]}
        for level, owned in specs
    ]
    return {
        "id": route_id,
        "summary": route_id,
        "duration_min": duration_min,
        "distance_mi": sum(owned for _, owned in specs),
        "checkpoints": checkpoints,
    }


def test_metrics_are_mile_weighted() -> None:
    """A5/A6: miles sum per level; avg risk is the mile-weighted mean score."""
    route = make_route("route-1", 600, [("severe", 10), ("low", 90)])
    metrics = recommend.compute_metrics(route)
    assert metrics["severe_miles"] == 10
    assert metrics["high_miles"] == 0
    assert metrics["no_travel_miles"] == 0
    assert metrics["moderate_miles"] == 0
    assert metrics["avg_risk"] == pytest.approx((4 * 10 + 1 * 90) / 100)
    assert metrics["worst_level"] == "severe"
    assert metrics["duration_min"] == 600
    assert metrics["distance_mi"] == 100


def test_fewest_severe_miles_wins() -> None:
    """Section 7: A (0 severe, 30 high) beats B (5 severe, 0 high)."""
    route_a = make_route("route-a", 600, [("high", 30), ("low", 70)])
    route_b = make_route("route-b", 500, [("severe", 5), ("low", 95)])
    ranked, _ = recommend.rank_routes([route_b, route_a])
    assert ranked[0]["id"] == "route-a"
    assert ranked[0]["rank"] == 1
    assert ranked[0]["recommended"] is True
    assert ranked[1]["rank"] == 2
    assert ranked[1]["recommended"] is False


def test_lower_avg_risk_breaks_severe_high_tie() -> None:
    """Section 7: equal severe & high miles -> lower average risk wins,
    even against a faster route."""
    route_a = make_route("route-a", 400, [("high", 10), ("moderate", 90)])
    route_b = make_route("route-b", 600, [("high", 10), ("low", 90)])
    ranked, _ = recommend.rank_routes([route_a, route_b])
    assert ranked[0]["id"] == "route-b"


def test_shorter_duration_breaks_full_tie() -> None:
    """Section 7: identical risk profiles -> the faster route wins."""
    specs = [("moderate", 40), ("low", 60)]
    slow = make_route("route-slow", 500, specs)
    fast = make_route("route-fast", 400, specs)
    ranked, _ = recommend.rank_routes([slow, fast])
    assert ranked[0]["id"] == "route-fast"


def test_no_travel_ranks_below_any_route_without() -> None:
    """A7: any No Travel miles rank a route last, however bad the other is."""
    route_a = make_route("route-a", 300, [("no_travel", 1), ("low", 99)])
    route_b = make_route("route-b", 900, [("severe", 50), ("low", 50)])
    ranked, _ = recommend.rank_routes([route_a, route_b])
    assert ranked[0]["id"] == "route-b"
    assert ranked[1]["id"] == "route-a"


def test_single_route_is_recommended() -> None:
    """Section 7: a single route ranks 1 and is recommended."""
    only = make_route("route-1", 500, [("low", 100)])
    ranked, explanation = recommend.rank_routes([only])
    assert len(ranked) == 1
    assert ranked[0]["rank"] == 1
    assert ranked[0]["recommended"] is True
    assert "only route" in explanation


def test_exact_ties_are_stable() -> None:
    """Section 7: identical routes keep their original relative order."""
    specs = [("low", 50), ("moderate", 50)]
    first = make_route("route-first", 500, specs)
    second = make_route("route-second", 500, specs)
    ranked, _ = recommend.rank_routes([first, second])
    assert [r["id"] for r in ranked] == ["route-first", "route-second"]


def test_explanation_compares_severe_miles_and_fastest() -> None:
    """Section 7: the explanation names the severe-mile advantage and the
    time difference against the fastest route."""
    route_a = make_route("route-a", 600, [("high", 30), ("low", 70)])
    route_b = make_route("route-b", 500, [("severe", 5), ("low", 95)])
    _, explanation = recommend.rank_routes([route_a, route_b])
    assert "0 severe miles" in explanation
    assert "5" in explanation  # the other route's severe miles
    assert "100 min longer" in explanation  # 600 vs fastest 500
