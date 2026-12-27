import json
import shutil
from pathlib import Path

import pytest

from terrarium import garden, place
from terrarium.__main__ import _location

ZI = next((Path(p) for p in __import__("zoneinfo").TZPATH if (Path(p) / "Australia" / "Sydney").exists()), None)
pytestmark = pytest.mark.skipif(ZI is None, reason="no system tz database")


def test_zone_from_the_environment():
    assert place.zone({"TERRARIUM_TZ": "Australia/Sydney", "TZ": "Europe/Rome"}) == "Australia/Sydney"
    assert place.zone({"TZ": ":Europe/Rome"}) == "Europe/Rome"
    assert place.zone({"TERRARIUM_TZ": "../../etc/passwd", "TZ": "Asia/Tokyo"}) == "Asia/Tokyo"


def test_zone_from_a_mounted_localtime(tmp_path):
    copy = tmp_path / "localtime"                       # what Docker mounts: the content, without the name
    shutil.copy(ZI / "Australia" / "Sydney", copy)
    assert place.zone({"TERRARIUM_LOCALTIME": str(copy)}) == "Australia/Sydney"


def test_coordinates():
    syd = place.coordinates("Australia/Sydney")
    assert abs(syd["lat"] + 33.87) < .1 and abs(syd["lon"] - 151.2) < .1
    assert place.coordinates("Etc/UTC") is None and place.coordinates("UTC") is None and place.coordinates(None) is None
    assert _location({"TERRARIUM_LAT": "1", "TERRARIUM_LON": "2"}, "Australia/Sydney") == {"lat": 1.0, "lon": 2.0}
    assert _location({}, "Europe/Rome")["lat"] > 40


def test_the_garden_says_its_time_zone():
    assert garden.build({}, timezone="Australia/Sydney")["timezone"] == "Australia/Sydney"


def test_place_api():
    from test_server import get, local, start
    from terrarium.greenhouse import Greenhouse
    httpd, base = start(Greenhouse([local("web", "calm")]))
    try:
        s, _, body = get(base + "/api/place?tz=Asia/Tokyo")
        assert s == 200 and json.loads(body)["lat"] > 35
        assert get(base + "/api/place?tz=Etc/UTC")[0] == 404 and get(base + "/api/place?tz=../x")[0] == 404
    finally:
        httpd.shutdown()
