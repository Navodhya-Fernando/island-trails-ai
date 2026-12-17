"""Tests for app/directions.py (no network)."""

from app import directions as d
from app.route import Stop

PLACES = {
    "CEN-05": Stop(place_id="CEN-05", place_name="Sigiriya", province="Central",
                   lat=7.957, lon=80.7603),
    "CEN-01": Stop(place_id="CEN-01", place_name="Temple of the Tooth", province="Central",
                   lat=7.2936, lon=80.6413),
}
COLOMBO = Stop(place_id="START", place_name="Colombo", province="", lat=6.9271, lon=79.8612)


def test_directions_questions():
    for q in ["How do I get there?", "How can we get to Sigiriya?", "directions to Kandy",
              "What's the best way to Sigiriya?", "how to reach Ella"]:
        assert d.is_directions_question(q), q
    assert not d.is_directions_question("What is special about Sigiriya?")


def test_origin_in_question_and_cleaning():
    assert d.origin_in_question("How do I get to Sigiriya from Colombo?") == "Colombo"
    assert d.origin_in_question("How do I get to Sigiriya?") is None
    assert d.clean_origin("I'm staying in Negombo.") == "Negombo"
    assert d.clean_origin("my hotel is in Kandy") == "Kandy"
    assert d.clean_origin("We are staying at Ella") == "Ella"
    assert d.clean_origin("Colombo") == "Colombo"


def test_pending_destination_reads_guide_question_from_history():
    history = [{"role": "user", "content": "How do I get there?"},
               {"role": "assistant", "content": d.ask_origin_text(PLACES["CEN-05"])}]
    assert d.pending_destination(history, PLACES).place_id == "CEN-05"
    assert d.pending_destination(history + [{"role": "user", "content": "x"},
                                            {"role": "assistant", "content": "Sure [1]."}],
                                 PLACES) is None
    assert d.pending_destination([], PLACES) is None
    not_found = "I couldn't find \"Atlantis\" on the map.\n\n" + d.ask_origin_text(PLACES["CEN-05"])
    assert d.pending_destination([{"role": "assistant", "content": not_found}], PLACES) is not None


def test_resolve_origin_prefers_our_places_then_openstreetmap():
    stop, how = d.resolve_origin("I'm staying near the Temple of the Tooth", PLACES,
                                 lookup=lambda name: None)
    assert stop.place_id == "CEN-01" and how == "our places"
    stop, how = d.resolve_origin("I'm staying in Colombo", PLACES, lookup=lambda name: COLOMBO)
    assert stop is COLOMBO and how == "OpenStreetMap"
    stop, how = d.resolve_origin("Atlantis", PLACES, lookup=lambda name: None)
    assert stop is None


def test_town_origin_does_not_resolve_to_landmark():
    museum = Stop(place_id="WST-01", place_name="Colombo National Museum", province="Western",
                  lat=6.91, lon=79.86)
    places = {**PLACES, museum.place_id: museum}
    stop, how = d.resolve_origin("I am staying in Colombo", places, lookup=lambda name: COLOMBO)
    assert stop is COLOMBO and how == "OpenStreetMap"
    stop, how = d.resolve_origin("Colombo National Museum", places, lookup=lambda name: None)
    assert stop == museum and how == "our places"
    assert d.resolve_origin("Colombo", places, lookup=lambda name: None) == (None, "")


def test_city_alias_is_geocoded_instead_of_temple():
    kandy = Stop(place_id="START", place_name="Kandy", province="", lat=7.29, lon=80.64)
    assert d.resolve_origin("Kandy", PLACES, lookup=lambda name: kandy) == (kandy, "OpenStreetMap")


def test_origin_is_removed_before_matching_destinations():
    assert d.origin_in_question("How do I get from Colombo to Sigiriya?") == "Colombo"
    assert "Colombo" not in d.destination_query("How do I get to Sigiriya from Colombo?")
    assert "Sigiriya" in d.destination_query("How do I get from Colombo to Sigiriya?")
