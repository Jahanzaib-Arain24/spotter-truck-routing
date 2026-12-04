"""DRF serializers for request validation (SPOTTER_BUILD_GUIDE.md, Section 8).

Field-level rules live here; trip-level business rules (departure window)
live in services/analyze.py. All failures surface as JSON {error, detail}.
"""

from rest_framework import serializers

MAX_LOAD_LB = 80_000  # Section 8 validation
INTERVAL_CHOICES = [10, 25, 50]  # A8


class PlaceSerializer(serializers.Serializer):
    """A geocoded place: coordinates plus an optional display label."""

    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)
    label = serializers.CharField(required=False, allow_blank=True, default="")


class AnalyzeRequestSerializer(serializers.Serializer):
    """POST /api/analyze/ request body (Section 8 contract)."""

    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure_time = serializers.DateTimeField()
    load_lb = serializers.IntegerField(min_value=0, max_value=MAX_LOAD_LB)
    interval_miles = serializers.ChoiceField(
        choices=INTERVAL_CHOICES, default=25, required=False
    )

    def validate(self, attrs: dict) -> dict:
        """Origin and destination must be different places (Section 8)."""
        origin, destination = attrs["origin"], attrs["destination"]
        if origin["lat"] == destination["lat"] and origin["lng"] == destination["lng"]:
            raise serializers.ValidationError(
                "Origin and destination must be different."
            )
        return attrs


class CoordinateSerializer(serializers.Serializer):
    """One GeoJSON [lng, lat] pair from a route geometry."""

    lng = serializers.FloatField(min_value=-180, max_value=180)
    lat = serializers.FloatField(min_value=-90, max_value=90)

    def to_internal_value(self, data):
        """Accept the pair as a 2-item list, validate it as an object."""
        if not isinstance(data, (list, tuple)) or len(data) != 2:
            raise serializers.ValidationError(
                "Each coordinate must be a [lng, lat] pair."
            )
        return super().to_internal_value({"lng": data[0], "lat": data[1]})


class HeatmapRequestSerializer(serializers.Serializer):
    """POST /api/heatmap/ request body (Sections 8 and 9).

    The frontend sends the simplified route geometries it already got
    from /api/analyze/ (services/heatmap.py documents this choice), so
    the payload is a list of coordinate lists, not route ids.
    """

    geometries = serializers.ListField(
        child=serializers.ListField(
            child=CoordinateSerializer(), min_length=2
        ),
        min_length=1,
    )
    load_lb = serializers.IntegerField(min_value=0, max_value=MAX_LOAD_LB)
