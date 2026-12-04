"""Route checkpoint sampling (SPOTTER_BUILD_GUIDE.md, Section 6; A5, A8, A10).

Pure functions only: no Django imports, no network. Turns a normalized
route (Section 6 shape) into checkpoints at mile 0, every `interval`
miles, and the destination. Each checkpoint carries its interpolated
position, its ETA (departure + cumulative seconds along the route, A10)
and the stretch of road it "owns" for risk-mile accounting (A5).
"""

from datetime import datetime, timedelta

from . import geo

# Distances closer than this to the destination count as the destination
# itself, so the final checkpoint is never duplicated (Section 6).
_SNAP_MILES = 0.01


def _checkpoint_miles(total_miles: float, interval_miles: int) -> list[float]:
    """Mile markers: 0, interval, 2*interval, ... and the destination."""
    miles = [0.0]
    marker = float(interval_miles)
    while marker < total_miles - _SNAP_MILES:
        miles.append(marker)
        marker += interval_miles
    if total_miles - miles[-1] > _SNAP_MILES:
        miles.append(float(total_miles))
    else:
        miles[-1] = float(total_miles)  # snap: last marker IS the destination
    return miles


def _owned_miles(miles: list[float], total_miles: float, index: int) -> float:
    """A5: a checkpoint owns half the gap on either side, clipped to the route."""
    start = 0.0 if index == 0 else (miles[index - 1] + miles[index]) / 2
    end = (
        float(total_miles)
        if index == len(miles) - 1
        else (miles[index] + miles[index + 1]) / 2
    )
    return end - start


def sample_checkpoints(
    route: dict, interval_miles: int, departure: datetime
) -> list[dict]:
    """Sample checkpoints along `route` every `interval_miles` miles.

    `route` is the normalized Section 6 dict (coordinates,
    cumulative_miles, cumulative_seconds, distance_mi). `departure` is a
    timezone-aware datetime. Each returned checkpoint has: mile, lat, lng,
    seconds_offset, eta (datetime), owned_miles.
    """
    coordinates = route["coordinates"]
    cumulative_miles = route["cumulative_miles"]
    cumulative_seconds = route["cumulative_seconds"]
    total_miles = float(route["distance_mi"])

    miles = _checkpoint_miles(total_miles, interval_miles)
    checkpoints = []
    for index, mile in enumerate(miles):
        lng, lat = geo.point_at_distance(coordinates, cumulative_miles, mile)
        seconds = geo.interpolate_at(cumulative_miles, cumulative_seconds, mile)
        checkpoints.append(
            {
                "mile": mile,
                "lat": lat,
                "lng": lng,
                "seconds_offset": seconds,
                "eta": departure + timedelta(seconds=seconds),
                "owned_miles": _owned_miles(miles, total_miles, index),
            }
        )
    return checkpoints
