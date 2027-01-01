"""Pure helpers for building 2GIS and Google Maps walking-direction URLs.

No network, no database, no LLM — just URL formatting.
Coordinate order matters:
- 2GIS uses longitude first:  lon,lat|lon,lat
- Google Maps uses latitude first: lat,lon
"""

from urllib.parse import quote, urlencode

TWOGIS_WALKING_BASE_URL: str = (
    "https://2gis.ae/dubai/directions/tab/pedestrian/points/"
)
GOOGLE_MAPS_DIR_BASE_URL: str = "https://www.google.com/maps/dir/"


def twogis_walking_url(
    from_lat: float,
    from_lon: float,
    to_lat: float,
    to_lon: float,
) -> str:
    """Return a 2GIS pedestrian walking-directions URL (longitude first)."""
    raw_points = f"{from_lon},{from_lat}|{to_lon},{to_lat}"
    encoded_points = quote(raw_points, safe="")
    return f"{TWOGIS_WALKING_BASE_URL}{encoded_points}"


def google_maps_walking_url(
    from_lat: float,
    from_lon: float,
    to_lat: float,
    to_lon: float,
) -> str:
    """Return a Google Maps walking-directions URL (latitude first)."""
    query = urlencode(
        {
            "api": 1,
            "origin": f"{from_lat},{from_lon}",
            "destination": f"{to_lat},{to_lon}",
            "travelmode": "walking",
        }
    )
    return f"{GOOGLE_MAPS_DIR_BASE_URL}?{query}"
