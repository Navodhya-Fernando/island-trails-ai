"""Tests for app/route.py (no network: OSRM is faked or made to fail)."""

import requests

from app import route as rt

PLACES = {
    "CEN-01": rt.Stop(place_id="CEN-01", place_name="Temple of the Tooth", province="Central",
                      lat=7.2936, lon=80.6413),
    "CEN-05": rt.Stop(place_id="CEN-05", place_name="Sigiriya", province="Central",
                      lat=7.9570, lon=80.7603),
    "CEN-06": rt.Stop(place_id="CEN-06", place_name="Dambulla Cave Temple", province="Central",
                      lat=7.8567, lon=80.6492),
    "UVA-01": rt.Stop(place_id="UVA-01", place_name="Nine Arch Bridge", province="Uva",
                      lat=6.8768, lon=81.0608),
}


def test_find_places_in_mention_order_and_plural_names():
    text = "Plan a route from the Temple of the Tooth to Sigiriya and the Nine Arches Bridge"
    found = rt.find_places(text, PLACES)
    assert [s.place_id for s in found] == ["CEN-01", "CEN-05", "UVA-01"]
    assert rt.find_places("tell me about tea", PLACES) == []


def test_find_places_by_short_names_and_aliases():
    found = rt.find_places("Drive from Kandy to Dambulla, then Sigiriya", PLACES)
    assert [s.place_id for s in found] == ["CEN-01", "CEN-06", "CEN-05"]
    # "temple" alone is too common to pick a place
    assert rt.find_places("which temple is nicest", PLACES) == []


def test_route_question_detection():
    assert rt.is_route_question("Plan a trip from Kandy to Sigiriya")
    assert rt.is_route_question("What's the best route between Sigiriya and Dambulla?")
    assert not rt.is_route_question("What is special about Sigiriya?")


def test_best_order_starts_at_first_and_avoids_zigzag():
    # Kandy, then far-away Sigiriya, then Dambulla (between them): Dambulla should come second
    stops = [PLACES["CEN-01"], PLACES["CEN-05"], PLACES["CEN-06"]]
    order = rt.best_order(stops)
    assert order[0] == 0 and [stops[i].place_id for i in order] == ["CEN-01", "CEN-06", "CEN-05"]


class FailingSession:
    def get(self, *args, **kwargs):
        raise requests.ConnectionError("offline")


def test_falls_back_to_estimate_when_osrm_is_down():
    route = rt.plan_route([PLACES["CEN-01"], PLACES["CEN-05"], PLACES["CEN-06"]], FailingSession())
    assert route.method == "estimate"
    assert len(route.legs) == 2 and route.distance_km > 0 and route.duration_min > 0
    assert route.geometry[0] == [7.2936, 80.6413]
    assert "estimated" in rt.describe(route)


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class FakeOsrm:
    def __init__(self):
        self.url = ""

    def get(self, url, **kwargs):
        self.url = url
        return FakeResponse({
            "code": "Ok",
            # input order: Kandy, Sigiriya, Dambulla -> visit Kandy, Dambulla, Sigiriya
            "waypoints": [{"waypoint_index": 0}, {"waypoint_index": 2}, {"waypoint_index": 1}],
            "trips": [{
                "distance": 92500, "duration": 9300,
                "legs": [{"distance": 72000, "duration": 6900}, {"distance": 20500, "duration": 2400}],
                "geometry": {"coordinates": [[80.64, 7.29], [80.65, 7.86], [80.76, 7.96]]},
            }],
        })


def test_osrm_route_order_distances_and_geometry():
    fake = FakeOsrm()
    route = rt.plan_route([PLACES["CEN-01"], PLACES["CEN-05"], PLACES["CEN-06"]], fake)
    assert "80.641300,7.293600;80.760300,7.957000" in fake.url
    assert route.method == "osrm"
    assert [s.place_id for s in route.stops] == ["CEN-01", "CEN-06", "CEN-05"]
    assert route.legs[0].distance_km == 72.0 and route.legs[0].duration_min == 115
    assert route.distance_km == 92.5 and route.geometry[0] == [7.29, 80.64]
    text = rt.describe(route)
    assert "1. **Temple of the Tooth** (start)" in text and "2 h 35 min" in text


def test_load_places_skips_rows_without_coordinates(tmp_path):
    path = tmp_path / "place_meta.csv"
    path.write_text("place_id,place_name,province,latitude,longitude\n"
                    "CEN-05,Sigiriya,Central,7.957,80.7603\nNCP-05,Ritigala,North Central,,\n",
                    encoding="utf-8")
    rt.load_places.cache_clear()
    places = rt.load_places(path)
    rt.load_places.cache_clear()
    assert list(places) == ["CEN-05"]
