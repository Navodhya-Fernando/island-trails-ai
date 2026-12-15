"""Tests for ingest/place_meta.py with a fake Wikipedia (no network)."""

import csv

from ingest import place_meta as pm


class FakeWiki(pm.WikiClient):
    def __init__(self):
        self.calls = []

    def query(self, **params):
        self.calls.append(params)
        if params.get("generator") == "search":
            return {"query": {"pages": [
                {"title": "Elsewhere", "index": 1},
                {"title": "Hidden Falls", "index": 2, "pageimage": "Falls.jpg",
                 "coordinates": [{"lat": 6.9, "lon": 80.8}]}]}}
        if params.get("prop") == "imageinfo":
            return {"query": {"pages": [{"title": "File:Sigiriya.jpg", "imageinfo": [{
                "thumburl": "https://upload.wikimedia.org/s.jpg",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Sigiriya.jpg",
                "extmetadata": {"Artist": {"value": "<a href='x'>Jane</a>"},
                                "LicenseShortName": {"value": "CC BY-SA 4.0"},
                                "LicenseUrl": {"value": "https://creativecommons.org/l"}}}]}]}}
        return {"query": {
            "redirects": [{"from": "Lion Rock", "to": "Sigiriya"}],
            "pages": [
                {"title": "Sigiriya", "pageimage": "Sigiriya.jpg",
                 "coordinates": [{"lat": 7.957, "lon": 80.7603}]},
                {"title": "Nine Arches Bridge", "coordinates": [{"lat": 52.0, "lon": -1.0}]},
                {"title": "Nowhere", "missing": True},
            ]}}


def _places():
    return [
        pm.PlaceMeta("CEN-05", "Sigiriya", "Central", wikipedia_title="Lion Rock"),
        pm.PlaceMeta("UVA-02", "Nine Arches Bridge", "Uva", wikipedia_title="Nine Arches Bridge"),
        pm.PlaceMeta("SAB-09", "Hidden Falls", "Sabaragamuwa"),
    ]


def test_title_from_url():
    assert pm.title_from_url("https://en.wikipedia.org/wiki/Adam%27s_Peak") == "Adam's Peak"
    assert pm.title_from_url("https://example.lk/page") == ""


def test_collect_coordinates_photos_search_and_bounds():
    places = pm.collect(_places(), FakeWiki())
    sig, bridge, falls = places
    assert (sig.latitude, sig.longitude, sig.coord_source) == ("7.957000", "80.760300", "wikipedia")
    assert sig.photo_url.endswith("s.jpg") and sig.photo_author == "Jane"
    assert sig.photo_licence == "CC BY-SA 4.0"
    # the English bridge is outside Sri Lanka, so it is rejected; search then finds Hidden Falls
    assert "outside Sri Lanka" in bridge.note
    assert falls.coord_source == "search" and "please check" in falls.note
    assert falls.wikipedia_title == "Hidden Falls"


def test_manual_coordinates_win():
    manual = {"UVA-02": {"place_id": "UVA-02", "latitude": "6.8768", "longitude": "81.0608",
                         "note": "checked on OpenStreetMap"}}
    places = pm.collect(_places(), FakeWiki(), manual)
    bridge = places[1]
    assert (bridge.latitude, bridge.coord_source) == ("6.876800", "manual")
    assert bridge.note == "checked on OpenStreetMap"


def test_read_places_and_write_csv(tmp_path):
    (tmp_path / "CEN.csv").write_text(
        "place_id,place_name,wikipedia_url\nCEN-05,Sigiriya,https://en.wikipedia.org/wiki/Sigiriya\n",
        encoding="utf-8")
    (tmp_path / "place_meta.csv").write_text("ignored\n", encoding="utf-8")
    places = pm.read_places(tmp_path)
    assert [p.place_id for p in places] == ["CEN-05"] and places[0].province == "Central"
    out = tmp_path / "out.csv"
    pm.write_csv(places, out)
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert rows[0]["wikipedia_title"] == "Sigiriya" and "latitude" in rows[0]


class FakeOsm(pm.OsmClient):
    def __init__(self, answer):
        self.answer = answer
        self.asked = []

    def lookup(self, name, province):
        self.asked.append((name, province))
        return self.answer


def test_openstreetmap_comes_before_name_search():
    osm = FakeOsm((7.9283, 81.5612, "Pasikudah, Batticaloa District, Sri Lanka"))
    places = pm.collect(_places(), FakeWiki(), osm=osm)
    falls = places[2]
    assert falls.coord_source == "openstreetmap" and falls.latitude == "7.928300"
    assert "please check" in falls.note
    assert ("Hidden Falls", "Sabaragamuwa") in osm.asked
    # places with good Wikipedia coordinates are not sent to OpenStreetMap
    assert all(name != "Sigiriya" for name, _ in osm.asked)


def test_name_search_still_used_when_openstreetmap_finds_nothing():
    places = pm.collect(_places(), FakeWiki(), osm=FakeOsm(None))
    assert places[2].coord_source == "search"
