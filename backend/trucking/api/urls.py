"""URL routes for the trucking API (mounted under /api/ by config.urls)."""

from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("geocode/", views.geocode, name="geocode"),
    path("analyze/", views.analyze_trip, name="analyze"),
    path("heatmap/", views.heatmap_grid, name="heatmap"),
]
