"""Tests for trucking.services.risk (SPOTTER_BUILD_GUIDE.md, Section 5).

Written BEFORE the implementation. Every mandatory case listed in Section 5
is included verbatim: wind boundaries, rain boundaries, snow boundaries,
load rules, and combinations. Boundary semantics follow assumption A1
(lower bound inclusive; rain 1.00 and snow 3.0 are Severe).
"""

import pytest

from trucking.services.risk import classify

LIGHT_LOAD = 20_000  # lb, used wherever the guide says "load 20,000"


# --- Wind only (load 20,000) -------------------------------------------------

WIND_CASES = [
    (24.9, "low"),
    (25, "moderate"),
    (34.9, "moderate"),
    (35, "high"),
    (44.9, "high"),
    (45, "severe"),
    (54.9, "severe"),
    (55, "no_travel"),
]


@pytest.mark.parametrize("wind_mph, expected", WIND_CASES)
def test_wind_only_boundaries(wind_mph: float, expected: str) -> None:
    """Wind alone classifies exactly on the Section 5 boundaries."""
    result = classify(wind_mph=wind_mph, rain_in_hr=0.0, snow_in_hr=0.0, load_lb=LIGHT_LOAD)
    assert result["level"] == expected


# --- Rain only ---------------------------------------------------------------

RAIN_CASES = [
    (0.099, "low"),
    (0.10, "moderate"),
    (0.249, "moderate"),
    (0.25, "high"),
    (0.50, "severe"),
    (1.00, "severe"),  # A1: 1.00 is Severe, No Travel starts above 1.00
    (1.01, "no_travel"),
]


@pytest.mark.parametrize("rain_in_hr, expected", RAIN_CASES)
def test_rain_only_boundaries(rain_in_hr: float, expected: str) -> None:
    """Rain alone classifies exactly on the Section 5 boundaries."""
    result = classify(wind_mph=0.0, rain_in_hr=rain_in_hr, snow_in_hr=0.0, load_lb=LIGHT_LOAD)
    assert result["level"] == expected


# --- Snow only ---------------------------------------------------------------

SNOW_CASES = [
    (0.49, "low"),
    (0.5, "moderate"),
    (1.0, "high"),
    (2.0, "severe"),
    (3.0, "severe"),  # A1: 3.0 is Severe, No Travel starts above 3.0
    (3.01, "no_travel"),
]


@pytest.mark.parametrize("snow_in_hr, expected", SNOW_CASES)
def test_snow_only_boundaries(snow_in_hr: float, expected: str) -> None:
    """Snow alone classifies exactly on the Section 5 boundaries."""
    result = classify(wind_mph=0.0, rain_in_hr=0.0, snow_in_hr=snow_in_hr, load_lb=LIGHT_LOAD)
    assert result["level"] == expected


# --- Load rules --------------------------------------------------------------

LOAD_RULE_CASES = [
    # (wind_mph, load_lb, expected)
    (50, 30_001, "no_travel"),  # 45-54 mph and load > 30,000 lb
    (50, 30_000, "severe"),  # exactly 30,000 lb: rule does not trigger
    (40, 40_001, "severe"),  # 35-44 mph and load > 40,000 lb raises to Severe
    (40, 40_000, "high"),  # exactly 40,000 lb: rule does not trigger
    (55, 0, "no_travel"),  # >= 55 mph: No Travel for any load
    (55, 80_000, "no_travel"),
    (30, 80_000, "moderate"),  # load has no effect outside the rule bands
]


@pytest.mark.parametrize("wind_mph, load_lb, expected", LOAD_RULE_CASES)
def test_load_rules(wind_mph: float, load_lb: int, expected: str) -> None:
    """Load rules raise (never lower) the wind-based level per Section 5."""
    result = classify(wind_mph=wind_mph, rain_in_hr=0.0, snow_in_hr=0.0, load_lb=load_lb)
    assert result["level"] == expected


# --- Combinations ------------------------------------------------------------

COMBINATION_CASES = [
    # (wind_mph, rain_in_hr, snow_in_hr, load_lb, expected)
    (20, 0.6, 0.0, LIGHT_LOAD, "severe"),  # rain dominates
    (40, 0.3, 0.0, 45_000, "severe"),  # high + high + heavy load rule
    (0, 0.0, 0.0, LIGHT_LOAD, "low"),  # all zero
]


@pytest.mark.parametrize(
    "wind_mph, rain_in_hr, snow_in_hr, load_lb, expected", COMBINATION_CASES
)
def test_combinations(
    wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: int, expected: str
) -> None:
    """Checkpoint risk is the worst condition after load rules (A2)."""
    result = classify(
        wind_mph=wind_mph, rain_in_hr=rain_in_hr, snow_in_hr=snow_in_hr, load_lb=load_lb
    )
    assert result["level"] == expected


# --- Return contract (Section 5: level, score, drivers, load_rule_applied) ---

SCORE_CASES = [
    # (kwargs, expected level, expected score per A6: Low=1 ... No Travel=5)
    (dict(wind_mph=0.0, rain_in_hr=0.0, snow_in_hr=0.0), "low", 1),
    (dict(wind_mph=30.0, rain_in_hr=0.0, snow_in_hr=0.0), "moderate", 2),
    (dict(wind_mph=40.0, rain_in_hr=0.0, snow_in_hr=0.0), "high", 3),
    (dict(wind_mph=50.0, rain_in_hr=0.0, snow_in_hr=0.0), "severe", 4),
    (dict(wind_mph=60.0, rain_in_hr=0.0, snow_in_hr=0.0), "no_travel", 5),
]


@pytest.mark.parametrize("kwargs, expected_level, expected_score", SCORE_CASES)
def test_score_matches_level(kwargs: dict, expected_level: str, expected_score: int) -> None:
    """Score is the A6 numeric value of the final level."""
    result = classify(load_lb=LIGHT_LOAD, **kwargs)
    assert result["level"] == expected_level
    assert result["score"] == expected_score


def test_drivers_cover_all_conditions_with_reasons() -> None:
    """Every condition appears in drivers with its own level and reason."""
    result = classify(wind_mph=50.0, rain_in_hr=0.3, snow_in_hr=1.5, load_lb=LIGHT_LOAD)
    drivers = {driver["condition"]: driver for driver in result["drivers"]}
    assert set(drivers) == {"wind", "rain", "snow"}
    assert drivers["wind"]["level"] == "severe"
    assert drivers["rain"]["level"] == "high"
    assert drivers["snow"]["level"] == "high"
    for driver in drivers.values():
        assert driver["reason"]


def test_load_rule_applied_reported_when_rule_triggers() -> None:
    """The 45-54 mph + >30,000 lb rule is named in load_rule_applied."""
    result = classify(wind_mph=50.0, rain_in_hr=0.0, snow_in_hr=0.0, load_lb=35_000)
    assert result["level"] == "no_travel"
    assert result["load_rule_applied"] is not None
    assert "30,000" in result["load_rule_applied"]


def test_load_rule_applied_none_when_no_rule_triggers() -> None:
    """Calm weather with a light load applies no load rule."""
    result = classify(wind_mph=10.0, rain_in_hr=0.0, snow_in_hr=0.0, load_lb=LIGHT_LOAD)
    assert result["level"] == "low"
    assert result["load_rule_applied"] is None
