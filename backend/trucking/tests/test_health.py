"""Phase 0 smoke test: the health endpoint responds as documented."""

import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_health_endpoint_returns_ok() -> None:
    """GET /api/health/ returns 200 with {"status": "ok"}."""
    client = APIClient()
    response = client.get("/api/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
