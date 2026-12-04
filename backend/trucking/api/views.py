"""Thin API views. Business logic lives in trucking.services.

Every error response uses the consistent JSON shape {error, detail}
(SPOTTER_BUILD_GUIDE.md, Section 8): 400 for invalid input, 502 for
upstream provider failures.
"""

from rest_framework.decorators import api_view
from rest_framework.response import Response

from trucking.services import analyze, geocoding, heatmap, routing

from .serializers import AnalyzeRequestSerializer, HeatmapRequestSerializer


def _error(error: str, detail, status: int) -> Response:
    """Build a consistent {error, detail} JSON error response."""
    return Response({"error": error, "detail": detail}, status=status)


@api_view(["GET"])
def health(request):
    """GET /api/health/ -> {"status": "ok"} (SPOTTER_BUILD_GUIDE.md, Section 8)."""
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode(request):
    """GET /api/geocode/?q=chicago -> {"results": [{label, lat, lng}]}."""
    query = request.query_params.get("q", "").strip()
    if not query:
        return _error(
            "validation_error", "Query parameter 'q' is required.", status=400
        )
    try:
        results = geocoding.geocode(query)
    except geocoding.GeocodingError as exc:
        return _error("geocoding_unavailable", str(exc), status=502)
    return Response({"results": results})


@api_view(["POST"])
def analyze_trip(request):
    """POST /api/analyze/ -> ranked routes with weather risk (Section 8)."""
    serializer = AnalyzeRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return _error("validation_error", serializer.errors, status=400)
    data = serializer.validated_data
    try:
        result = analyze.analyze_trip(
            origin=data["origin"],
            destination=data["destination"],
            departure_time=data["departure_time"],
            load_lb=data["load_lb"],
            interval_miles=data["interval_miles"],
        )
    except analyze.AnalysisError as exc:
        return _error("invalid_request", str(exc), status=400)
    except routing.RoutingError as exc:
        return _error("routing_unavailable", str(exc), status=502)
    return Response(result)


@api_view(["POST"])
def heatmap_grid(request):
    """POST /api/heatmap/ -> 49-hour corridor risk grid (Sections 8-9)."""
    serializer = HeatmapRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return _error("validation_error", serializer.errors, status=400)
    data = serializer.validated_data
    geometries = [
        [[point["lng"], point["lat"]] for point in geometry]
        for geometry in data["geometries"]
    ]
    try:
        result = heatmap.build_heatmap(geometries, load_lb=data["load_lb"])
    except heatmap.HeatmapError as exc:
        return _error("invalid_request", str(exc), status=400)
    return Response(result)
