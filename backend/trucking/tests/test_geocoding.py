"""Phase 3 tests for services/geocoding.py (guide Sections 3, 8; A9).

Mapbox Geocoding is mocked with `responses`; results are normalized to
{label, lat, lng} and restricted to the US (A9).
"""

import pytest
import responses

from trucking.services import geocoding

GEOCODE_URL = "https://api.mapbox.com/geocoding/v5/mapbox.places/chicago.json"


@pytest.fixture(autouse=True)
def mapbox_token(settings) -> None:
    """Give the geocoding service a (fake) token for the mocked calls."""
    settings.MAPBOX_TOKEN = "pk.test"


@responses.activate
def test_geocode_normalizes_mapbox_features() -> None:
    """Mapbox features become {label, lat, lng} results."""
    responses.add(
        responses.GET,
        GEOCODE_URL,
        json={
            "features": [
                {
                    "place_name": "Chicago, Illinois, United States",
                    "center": [-87.6298, 41.8781],
                },
                {
                    "place_name": "Chicago Heights, Illinois, United States",
                    "center": [-87.6359, 41.5062],
                },
            ]
        },
        status=200,
    )
    results = geocoding.geocode("chicago")
    assert results[0] == {
        "label": "Chicago, Illinois, United States",
        "lat": 41.8781,
        "lng": -87.6298,
    }
    assert len(results) == 2
    # The request must carry the US country restriction (A9).
    assert "country=us" in responses.calls[0].request.url


@responses.activate
def test_geocode_returns_at_most_five_results() -> None:
    """Section 8: the geocode endpoint returns max 5 results."""
    features = [
        {"place_name": f"Place {i}", "center": [-87.0 - i, 41.0]}
        for i in range(8)
    ]
    responses.add(responses.GET, GEOCODE_URL, json={"features": features}, status=200)
    assert len(geocoding.geocode("chicago")) == 5


@responses.activate
def test_geocode_no_matches_returns_empty_list() -> None:
    """No features is a valid empty result, not an error."""
    responses.add(responses.GET, GEOCODE_URL, json={"features": []}, status=200)
    assert geocoding.geocode("chicago") == []


def test_geocode_without_token_raises_clear_error(settings) -> None:
    """Without MAPBOX_TOKEN, geocoding fails with a clear message."""
    settings.MAPBOX_TOKEN = ""
    with pytest.raises(geocoding.GeocodingError, match="MAPBOX_TOKEN"):
        geocoding.geocode("chicago")


@responses.activate
def test_geocode_invalid_token_raises_clear_error() -> None:
    """HTTP 401 from Mapbox surfaces as a token error."""
    responses.add(
        responses.GET, GEOCODE_URL, json={"message": "Not Authorized"}, status=401
    )
    with pytest.raises(geocoding.GeocodingError, match="token"):
        geocoding.geocode("chicago")
