"""Route metrics and recommendation (SPOTTER_BUILD_GUIDE.md, Section 7).

Pure functions only: no Django imports, no network. Per-route metrics are
mile-weighted sums over checkpoints (A5, A6). Ranking follows A7 exactly:
fewest No Travel miles, then fewest Severe miles, then fewest High
miles, then lowest average risk, then shortest travel time. The sort is
stable, so exact ties keep the provider's original order.
"""

from .risk import LEVELS

# A route whose checkpoints are all unknown (weather unavailable) sorts
# behind routes with a known average risk when earlier keys tie.
_UNKNOWN_AVG_RISK = float("inf")


def compute_metrics(route: dict) -> dict:
    """Compute the Section 7 metrics for one analyzed route.

    `route["checkpoints"]` items carry owned_miles plus level/score from
    the risk engine; a checkpoint with level None (weather unavailable)
    is excluded from every mile sum and from the average.
    """
    miles_by_level = {level: 0.0 for level in LEVELS}
    weighted_score = 0.0
    known_miles = 0.0
    worst_level = None
    for checkpoint in route["checkpoints"]:
        level = checkpoint.get("level")
        if level is None:
            continue
        owned = checkpoint["owned_miles"]
        miles_by_level[level] += owned
        weighted_score += checkpoint["score"] * owned
        known_miles += owned
        if worst_level is None or LEVELS.index(level) > LEVELS.index(worst_level):
            worst_level = level
    return {
        "severe_miles": miles_by_level["severe"],
        "high_miles": miles_by_level["high"],
        "no_travel_miles": miles_by_level["no_travel"],
        "moderate_miles": miles_by_level["moderate"],
        "avg_risk": (weighted_score / known_miles) if known_miles > 0 else None,
        "duration_min": route["duration_min"],
        "distance_mi": route["distance_mi"],
        "worst_level": worst_level,
    }


def _sort_key(route: dict) -> tuple:
    """The A7 ranking key (ascending = best first)."""
    metrics = route["metrics"]
    avg_risk = metrics["avg_risk"]
    return (
        metrics["no_travel_miles"],
        metrics["severe_miles"],
        metrics["high_miles"],
        avg_risk if avg_risk is not None else _UNKNOWN_AVG_RISK,
        metrics["duration_min"],
    )


def _name(route: dict) -> str:
    """Display name for a route in the explanation text."""
    return route.get("summary") or route["id"]


def _fmt_miles(value: float) -> str:
    """Format a mile count compactly (5.0 -> '5', 12.5 -> '12.5')."""
    return f"{value:g}"


def build_explanation(ranked_routes: list[dict]) -> str:
    """Plain-English explanation of why the rank-1 route won (Section 7).

    Compares the recommended route's severe miles against the worst
    alternative and its duration against the fastest route.
    """
    if not ranked_routes:
        return ""
    best = ranked_routes[0]
    best_metrics = best["metrics"]
    if len(ranked_routes) == 1:
        return (
            f"{_name(best)} is the only route returned by the provider "
            "and is recommended by default."
        )
    others = ranked_routes[1:]
    worst_other = max(others, key=lambda r: r["metrics"]["severe_miles"])
    text = (
        f"{_name(best)} is recommended: it has "
        f"{_fmt_miles(best_metrics['severe_miles'])} severe miles"
    )
    if worst_other["metrics"]["severe_miles"] > best_metrics["severe_miles"]:
        text += (
            f" vs {_fmt_miles(worst_other['metrics']['severe_miles'])} "
            f"on {_name(worst_other)}"
        )
    fastest = min(ranked_routes, key=lambda r: r["metrics"]["duration_min"])
    if fastest is best:
        text += ", and it is also the fastest route."
    else:
        delta = best_metrics["duration_min"] - fastest["metrics"]["duration_min"]
        text += (
            f", and only {delta:.0f} min longer than the fastest route "
            f"({_name(fastest)})."
        )
    return text


def rank_routes(routes: list[dict]) -> tuple[list[dict], str]:
    """Rank analyzed routes and explain the recommendation.

    Each input route needs id, summary, duration_min, distance_mi and
    checkpoints (see compute_metrics). Returns (routes sorted best-first
    with metrics, rank and recommended added, explanation text). Input
    dicts are not mutated.
    """
    enriched = []
    for route in routes:
        copy = dict(route)
        copy["metrics"] = compute_metrics(route)
        enriched.append(copy)
    ranked = sorted(enriched, key=_sort_key)  # stable: ties keep input order
    for index, route in enumerate(ranked):
        route["rank"] = index + 1
        route["recommended"] = index == 0
    return ranked, build_explanation(ranked)
