"""Manual smoke check for the routing provider (guide Section 12, Phase 3).

Usage: python manage.py check_routes
Geocodes Chicago, IL and Denver, CO and prints the routes returned by the
configured provider (Mapbox when MAPBOX_TOKEN is set, OSRM otherwise),
with distance and duration. Makes real API calls; never used in tests.
"""

from django.core.management.base import BaseCommand

from trucking.services import geocoding, routing


class Command(BaseCommand):
    """Print the Chicago -> Denver routes from the configured provider."""

    help = "Print routes for Chicago, IL -> Denver, CO using the configured provider."

    def handle(self, *args, **options) -> None:
        """Geocode both cities, fetch routes, and print a one-line summary each."""
        origin = geocoding.geocode("Chicago, IL")[0]
        destination = geocoding.geocode("Denver, CO")[0]
        provider = routing.get_provider()
        self.stdout.write(f"Provider: {provider.name}")
        self.stdout.write(f"From: {origin['label']}  To: {destination['label']}")
        routes = provider.get_routes(origin, destination)
        for route in routes:
            self.stdout.write(
                f"{route['id']}: {route['summary'] or '(no summary)'} - "
                f"{route['distance_mi']:.1f} mi, {route['duration_min']:.0f} min, "
                f"{len(route['coordinates'])} geometry points"
            )
