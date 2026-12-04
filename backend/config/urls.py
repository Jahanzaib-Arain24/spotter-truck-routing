"""Root URL configuration: admin plus the trucking API under /api/."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("trucking.api.urls")),
]
