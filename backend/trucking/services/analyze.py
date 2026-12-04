"""Trip analysis pipeline (SPOTTER_BUILD_GUIDE.md, Sections 6-8).

Orchestrates: validate -> routes (routing) -> checkpoints (sampling) ->
weather at each ETA (weather) -> risk per checkpoint (risk) -> metrics
and ranking (recommend) -> the Section 8 response shape, with route
geometry simplified for the frontend. Checkpoints whose weather could
not be fetched keep risk level "unknown" - never silently Low
(Section 6) - and are excluded from the risk metrics.
"""

import logging
import time
from datetime import datetime, timedelta, timezone

from . import recommend, risk, routing, sampling, weather
from .geo import simplify_coordinates

logger = logging.getLogger(__name__)

FORECAST_HORIZON = timedelta(days=7)  # Open-Meteo forecast_days=7 (Section 6)
PAST_TOLERANCE = timedelta(hours=1)  # departure may be ~1h in the past (Section 8)

# Response coordinates are rounded to 5 decimals (~1 m): display and
# corridor sampling need no more, and it roughly halves the geometry
# share of the payload (Phase 9 payload check).
COORD_DECIMALS = 5

UNKNOWN_RISK = {
    "level": "unknown",
    "score": None,
    "reason": "Weather data unavailable for this checkpoint.",
}


class AnalysisError(Exception):
    """Raised for invalid trip inputs; the API maps it to HTTP 400."""


def _validate(origin: dict, destination: dict, departure: datetime, now: datetime) -> None:
    """Business-rule validation beyond field shapes (Section 8)."""
    if origin["lat"] == destination["lat"] and origin["lng"] == destination["lng"]:
        raise AnalysisError("Origin and destination must be different.")
    if departure < now - PAST_TOLERANCE:
        raise AnalysisError(
            "Departure time is more than 1 hour in the past; "
            "choose a departure in the future."
        )
    if departure > now + FORECAST_HORIZON:
        raise AnalysisError(
            "Departure time is beyond the 7-day weather forecast horizon."
        )


def _analyze_route(
    route: dict, checkpoints: list[dict], weather_results: list[dict], load_lb: float
) -> tuple[dict, dict]:
    """Assemble one route's response payload plus its metric checkpoints.

    Returns (response_route_without_ranking, route_for_recommend).
    """
    response_checkpoints = []
    metric_checkpoints = []
    for checkpoint, forecast in zip(checkpoints, weather_results):
        if forecast["weather_unavailable"]:
            risk_payload = dict(UNKNOWN_RISK)
            weather_payload = {
                "wind_mph": None,
                "gust_mph": None,
                "rain_in_hr": None,
                "snow_in_hr": None,
            }
            metric_checkpoints.append(
                {"owned_miles": checkpoint["owned_miles"], "level": None, "score": None}
            )
        else:
            result = risk.classify(
                forecast["wind_mph"],
                forecast["rain_in_hr"],
                forecast["snow_in_hr"],
                load_lb,
            )
            risk_payload = {
                "level": result["level"],
                "score": result["score"],
                "reason": result["reason"],
            }
            weather_payload = {
                "wind_mph": forecast["wind_mph"],
                "gust_mph": forecast["gust_mph"],
                "rain_in_hr": forecast["rain_in_hr"],
                "snow_in_hr": forecast["snow_in_hr"],
            }
            metric_checkpoints.append(
                {
                    "owned_miles": checkpoint["owned_miles"],
                    "level": result["level"],
                    "score": result["score"],
                }
            )
        response_checkpoints.append(
            {
                "mile": round(checkpoint["mile"], 1),
                "lat": round(checkpoint["lat"], COORD_DECIMALS),
                "lng": round(checkpoint["lng"], COORD_DECIMALS),
                "eta": checkpoint["eta"].isoformat(),
                "owned_miles": round(checkpoint["owned_miles"], 1),
                "weather": weather_payload,
                "risk": risk_payload,
                "forecast_extrapolated": forecast["forecast_extrapolated"],
                "weather_unavailable": forecast["weather_unavailable"],
            }
        )
    response_route = {
        "id": route["id"],
        "summary": route["summary"],
        "distance_mi": round(route["distance_mi"], 1),
        "duration_min": round(route["duration_min"]),
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [round(lng, COORD_DECIMALS), round(lat, COORD_DECIMALS)]
                for lng, lat in simplify_coordinates(route["coordinates"])
            ],
        },
        "checkpoints": response_checkpoints,
    }
    recommend_route = {
        "id": route["id"],
        "summary": route["summary"],
        "duration_min": route["duration_min"],
        "distance_mi": route["distance_mi"],
        "checkpoints": metric_checkpoints,
    }
    return response_route, recommend_route


def _rounded_metrics(metrics: dict) -> dict:
    """Round metric floats for the API response."""
    rounded = dict(metrics)
    for key in ("severe_miles", "high_miles", "no_travel_miles", "moderate_miles"):
        rounded[key] = round(metrics[key], 1)
    rounded["avg_risk"] = (
        round(metrics["avg_risk"], 2) if metrics["avg_risk"] is not None else None
    )
    rounded["duration_min"] = round(metrics["duration_min"])
    rounded["distance_mi"] = round(metrics["distance_mi"], 1)
    return rounded


def analyze_trip(
    origin: dict,
    destination: dict,
    departure_time: datetime,
    load_lb: float,
    interval_miles: int,
    provider: routing.RoutingProvider | None = None,
    now: datetime | None = None,
) -> dict:
    """Run the full analysis pipeline and return the Section 8 response.

    Raises AnalysisError for invalid inputs (HTTP 400) and lets
    routing.RoutingError propagate for provider failures (HTTP 502).
    """
    now = now or datetime.now(timezone.utc)
    _validate(origin, destination, departure_time, now)

    # Per-stage timings (Phase 9 profiling): one INFO log line per
    # analysis so slow stages are visible in the server logs.
    started = time.perf_counter()
    provider = provider or routing.get_provider()
    routes = provider.get_routes(origin, destination)
    routing_done = time.perf_counter()

    sampled = [
        (route, sampling.sample_checkpoints(route, interval_miles, departure_time))
        for route in routes
    ]
    all_points = [
        {"lat": cp["lat"], "lng": cp["lng"], "eta": cp["eta"]}
        for _route, checkpoints in sampled
        for cp in checkpoints
    ]
    sampling_done = time.perf_counter()
    weather_results = weather.get_weather(all_points)
    weather_done = time.perf_counter()

    response_routes: dict[str, dict] = {}
    recommend_routes = []
    unavailable_count = 0
    offset = 0
    for route, checkpoints in sampled:
        route_weather = weather_results[offset : offset + len(checkpoints)]
        offset += len(checkpoints)
        unavailable_count += sum(
            1 for result in route_weather if result["weather_unavailable"]
        )
        response_route, recommend_route = _analyze_route(
            route, checkpoints, route_weather, load_lb
        )
        response_route["arrival_time"] = (
            departure_time + timedelta(minutes=route["duration_min"])
        ).isoformat()
        response_routes[route["id"]] = response_route
        recommend_routes.append(recommend_route)

    ranked, explanation = recommend.rank_routes(recommend_routes)

    ordered_routes = []
    for ranked_route in ranked:
        payload = response_routes[ranked_route["id"]]
        payload["metrics"] = _rounded_metrics(ranked_route["metrics"])
        payload["rank"] = ranked_route["rank"]
        payload["recommended"] = ranked_route["recommended"]
        ordered_routes.append(payload)

    warnings = []
    if unavailable_count:
        warnings.append(
            f"Weather unavailable for {unavailable_count} checkpoint(s); "
            "risk for those stretches is unknown."
        )
    if ranked and all(r["metrics"]["no_travel_miles"] > 0 for r in ranked):
        warnings.append(
            "Do not travel on any route at this time: "
            "every route includes No Travel conditions."
        )

    finished = time.perf_counter()
    logger.info(
        "analyze_trip stages: routing=%.0fms sampling=%.0fms weather=%.0fms "
        "classify+rank=%.0fms total=%.0fms routes=%d checkpoints=%d",
        (routing_done - started) * 1000,
        (sampling_done - routing_done) * 1000,
        (weather_done - sampling_done) * 1000,
        (finished - weather_done) * 1000,
        (finished - started) * 1000,
        len(routes),
        len(all_points),
    )

    return {
        "routes": ordered_routes,
        "recommended_route_id": ranked[0]["id"] if ranked else None,
        "explanation": explanation,
        "warnings": warnings,
        "routes_returned": len(routes),
    }
