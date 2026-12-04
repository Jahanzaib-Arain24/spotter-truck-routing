"""Weather risk engine (SPOTTER_BUILD_GUIDE.md, Section 5; assumptions A1-A3).

Pure functions only: no Django imports, no network. Classifies one
checkpoint's weather into a risk level using the fixed threshold table,
then applies the load rules, which can only raise the level (A2).

Boundary semantics (A1): lower bounds are inclusive; rain 1.00 in/hr and
snow 3.0 in/hr are Severe, No Travel starts strictly above them.
Wind gusts are never used here (A3); classification uses sustained wind.
"""

LEVELS = ["low", "moderate", "high", "severe", "no_travel"]  # index = severity

# A6: numeric score per level (Low=1 ... No Travel=5).
SCORES = {level: index + 1 for index, level in enumerate(LEVELS)}

_LABELS = {
    "low": "Low",
    "moderate": "Moderate",
    "high": "High",
    "severe": "Severe",
    "no_travel": "No Travel",
}

# Human-readable band text per condition and level, used in reason strings.
_WIND_BANDS = {
    "low": "<25 mph",
    "moderate": "25–34 mph",
    "high": "35–44 mph",
    "severe": "45–54 mph",
    "no_travel": "≥55 mph",
}
_RAIN_BANDS = {
    "low": "<0.10 in/hr",
    "moderate": "0.10–0.25 in/hr",
    "high": "0.25–0.50 in/hr",
    "severe": "0.50–1.00 in/hr",
    "no_travel": ">1.00 in/hr",
}
_SNOW_BANDS = {
    "low": "<0.5 in/hr",
    "moderate": "0.5–1.0 in/hr",
    "high": "1.0–2.0 in/hr",
    "severe": "2.0–3.0 in/hr",
    "no_travel": ">3.0 in/hr",
}


def _fmt(value: float) -> str:
    """Format a measurement compactly (50.0 → '50', 0.099 → '0.099')."""
    return f"{value:g}"


def wind_level(wind_mph: float) -> str:
    """Risk level for sustained wind speed in mph (Section 5 table)."""
    if wind_mph < 25:
        return "low"
    if wind_mph < 35:
        return "moderate"
    if wind_mph < 45:
        return "high"
    if wind_mph < 55:
        return "severe"
    return "no_travel"


def rain_level(rain_in_hr: float) -> str:
    """Risk level for rain rate in inches/hour (Section 5 table, A1)."""
    if rain_in_hr < 0.10:
        return "low"
    if rain_in_hr < 0.25:
        return "moderate"
    if rain_in_hr < 0.50:
        return "high"
    if rain_in_hr <= 1.00:  # A1: exactly 1.00 is Severe
        return "severe"
    return "no_travel"


def snow_level(snow_in_hr: float) -> str:
    """Risk level for snowfall rate in inches/hour (Section 5 table, A1)."""
    if snow_in_hr < 0.5:
        return "low"
    if snow_in_hr < 1.0:
        return "moderate"
    if snow_in_hr < 2.0:
        return "high"
    if snow_in_hr <= 3.0:  # A1: exactly 3.0 is Severe
        return "severe"
    return "no_travel"


def _worst(*levels: str) -> str:
    """Return the most severe of the given levels."""
    return max(levels, key=LEVELS.index)


def _load_rule(wind_mph: float, load_lb: float) -> tuple[str | None, str | None]:
    """Evaluate the load rules for a wind speed and load.

    Returns (level the rules force, human-readable rule text), or
    (None, None) when no load rule triggers. Rules (Section 5):
    wind >= 55 mph is No Travel for any load; 45–54 mph with a load over
    30,000 lb is No Travel; 35–44 mph with a load over 40,000 lb is at
    least Severe.
    """
    if wind_mph >= 55:
        return (
            "no_travel",
            f"Wind {_fmt(wind_mph)} mph → No Travel (≥55 mph for any load)",
        )
    if 45 <= wind_mph < 55 and load_lb > 30_000:
        return (
            "no_travel",
            f"Wind {_fmt(wind_mph)} mph with {load_lb:,.0f} lb load → No Travel "
            "(45–54 mph and load >30,000 lb)",
        )
    if 35 <= wind_mph < 45 and load_lb > 40_000:
        return (
            "severe",
            f"Wind {_fmt(wind_mph)} mph with {load_lb:,.0f} lb load → Severe "
            "(35–44 mph and load >40,000 lb)",
        )
    return None, None


def classify(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> dict:
    """Classify one checkpoint's weather into a final risk level.

    The base level is the worst of the wind, rain and snow levels; the
    load rules are applied on top and can only raise it (A2). Returns a
    dict with the final level, its A6 score, one driver entry per
    condition (each with its own level and human-readable reason), the
    load rule text if a rule triggered, and a single headline reason
    naming whatever determined the final level (used by the API response
    in Section 8).
    """
    wind = wind_level(wind_mph)
    rain = rain_level(rain_in_hr)
    snow = snow_level(snow_in_hr)

    drivers = [
        {
            "condition": "wind",
            "level": wind,
            "reason": f"Wind {_fmt(wind_mph)} mph → {_LABELS[wind]} ({_WIND_BANDS[wind]})",
        },
        {
            "condition": "rain",
            "level": rain,
            "reason": f"Rain {_fmt(rain_in_hr)} in/hr → {_LABELS[rain]} ({_RAIN_BANDS[rain]})",
        },
        {
            "condition": "snow",
            "level": snow,
            "reason": f"Snow {_fmt(snow_in_hr)} in/hr → {_LABELS[snow]} ({_SNOW_BANDS[snow]})",
        },
    ]

    base = _worst(wind, rain, snow)
    load_level, load_rule_applied = _load_rule(wind_mph, load_lb)

    final = _worst(base, load_level) if load_level is not None else base

    if load_rule_applied is not None and load_level == final:
        reason = load_rule_applied
    else:
        reason = next(driver["reason"] for driver in drivers if driver["level"] == final)

    return {
        "level": final,
        "score": SCORES[final],
        "drivers": drivers,
        "load_rule_applied": load_rule_applied,
        "reason": reason,
    }
