"""Unit tests for pure walking-direction URL builders in app/agent/links.py."""

from urllib.parse import parse_qs, urlparse

from app.agent.links import google_maps_walking_url, twogis_walking_url

# Real Karama example: ADCB metro -> Karama destination (lat ~25.2, lon ~55.3)
ADCB_LAT = 25.244475
ADCB_LON = 55.298151
DEST_LAT = 25.246422
DEST_LON = 55.306593


def test_twogis_walking_url_matches_karama_example_lon_first() -> None:
    url = twogis_walking_url(ADCB_LAT, ADCB_LON, DEST_LAT, DEST_LON)

    expected = (
        "https://2gis.ae/dubai/directions/tab/pedestrian/points/"
        "55.298151%2C25.244475%7C55.306593%2C25.246422"
    )
    assert url == expected
    # Catch accidental lat,lon swap
    assert "25.244475%2C55.298151" not in url


def test_google_maps_walking_url_uses_lat_first() -> None:
    url = google_maps_walking_url(ADCB_LAT, ADCB_LON, DEST_LAT, DEST_LON)

    parsed = urlparse(url)
    params = parse_qs(parsed.query)

    assert parsed.scheme == "https"
    assert parsed.netloc == "www.google.com"
    assert parsed.path == "/maps/dir/"
    assert params == {
        "api": ["1"],
        "origin": [f"{ADCB_LAT},{ADCB_LON}"],
        "destination": [f"{DEST_LAT},{DEST_LON}"],
        "travelmode": ["walking"],
    }
    # Catch accidental lon,lat swap
    assert params["origin"] != [f"{ADCB_LON},{ADCB_LAT}"]


def test_twogis_and_google_maps_use_opposite_coordinate_orders() -> None:
    # Distinct lat/lon values make any accidental swap obvious
    twogis = twogis_walking_url(25.1, 55.2, 25.3, 55.4)
    gmaps = google_maps_walking_url(25.1, 55.2, 25.3, 55.4)

    # 2GIS: lon,lat|lon,lat
    assert twogis.endswith("/55.2%2C25.1%7C55.4%2C25.3")
    # Google Maps: origin=lat,lon & destination=lat,lon
    gmaps_params = parse_qs(urlparse(gmaps).query)
    assert gmaps_params["origin"] == ["25.1,55.2"]
    assert gmaps_params["destination"] == ["25.3,55.4"]
