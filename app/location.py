"""Synthetic store directory. ZIP anchors are illustrative, not postal data."""

from functools import cache
from math import asin, cos, radians, sin, sqrt

DEFAULT_ZIP = "60601"
DEFAULT_MILES = 5
ZIP_POINTS = {"60601": (41.885, -87.622), "60614": (41.922, -87.650)}
# Place a feasible store outside the initial radius to test the cutoff.
MARKET = {
    1: (41.898, -87.622),
    2: (41.850, -87.622),
    3: (41.885, -87.702),
    34: (41.966, -87.622),
}


class LocationError(ValueError):
    """The search area is outside this synthetic directory."""


def locations():
    """Keep the other markets on a deterministic grid away from the demo ZIPs."""
    for store in range(1, 1201):
        row, col = divmod(store - 1, 40)
        lat, lon = MARKET.get(store, (33 + row / 10, -91 + col / 10))
        yield {"store_id": store, "latitude": lat, "longitude": lon}


def miles(origin, destination):
    """Great-circle miles. Never round before testing the inclusive radius."""
    a, b = map(radians, origin)
    c, d = map(radians, destination)
    h = sin((c - a) / 2) ** 2 + cos(a) * cos(c) * sin((d - b) / 2) ** 2
    return 2 * 3958.8 * asin(sqrt(min(h, 1)))


@cache
def _directory(zip_code):
    # Only the known fixture ZIPs reach this cache, never an arbitrary radius.
    origin = ZIP_POINTS[zip_code]
    return sorted(
        (miles(origin, (s["latitude"], s["longitude"])), s["store_id"])
        for s in locations()
    )


def nearby_stores(zip_code=DEFAULT_ZIP, radius_miles=DEFAULT_MILES):
    """Return store IDs and distances, closest first. Never widen the request."""
    if type(zip_code) is not str or zip_code not in ZIP_POINTS:
        raise LocationError("unsupported_zip")
    if type(radius_miles) not in (int, float) or not 0 < radius_miles <= 25:
        raise LocationError("invalid_radius")
    result = {}
    for distance, store in _directory(zip_code):
        if distance > radius_miles:
            break
        result[store] = distance
    return result
