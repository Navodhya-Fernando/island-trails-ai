"""Tests for the FastAPI backend (app/main.py), with search replaced by a fake."""

from fastapi.testclient import TestClient

import app.llm.answer as answer_module
from app.main import app, get_search
from app.schemas import REFUSAL

HIT = {
    "chunk_id": "CEN-01-wikipedia-001",
    "place_id": "CEN-01",
    "place_name": "Sigiriya",
    "province": "Central",
    "source_type": "wikipedia",
    "source_url": "https://en.wikipedia.org/wiki/Sigiriya",
    "title": "Sigiriya",
    "section": "Introduction",
    "format": "html",
    "date_downloaded": "2026-12-14",
    "text": "Sigiriya is an ancient rock fortress in the Matale District.",
    "score": 4.2,
    "rank": 1,
}
calls: list[dict] = []


def fake_search(query: str, k: int = 5, province: str | None = None) -> list[dict]:
    calls.append({"query": query, "k": k, "province": province})
    return [HIT] if "sigiriya" in query.lower() else []


def missing_index_search(*_args, **_kwargs) -> list[dict]:
    raise FileNotFoundError("data/index/bm25_index.json")


def _client(search=fake_search) -> TestClient:
    app.dependency_overrides[get_search] = lambda: search
    return TestClient(app)


def teardown_function() -> None:
    app.dependency_overrides.clear()
    calls.clear()


def test_health():
    body = _client().get("/health").json()
    assert body["status"] == "ok"
    assert "indexes_ready" in body


def test_ask_returns_cited_answer(monkeypatch):
    monkeypatch.setattr(
        answer_module,
        "_generate_with_groq",
        lambda *args, **kwargs: (
            "Sigiriya is an ancient rock fortress in the Matale District [1]."
        ),
    )

    resp = _client().post("/ask", json={"question": "Where is Sigiriya?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["refused"] is False
    assert "[1]" in body["answer"]
    assert body["sources"][0]["chunk_id"] == "CEN-01-wikipedia-001"
    assert body["sources"][0]["n"] == 1
    assert isinstance(body["latency_ms"], int)
    assert body["tool_calls"] == []


def test_ask_refuses_when_nothing_found():
    body = _client().post(
        "/ask", json={"question": "Best pizza in Rome?"}).json()
    assert body["refused"] is True
    assert body["answer"] == REFUSAL
    assert body["sources"] == []


def test_province_code_is_sent_to_search_as_name():
    _client().post("/ask", json={"question": "Sigiriya", "province": "CEN"})
    _client().post(
        "/ask", json={"question": "Sigiriya", "province": "All Provinces"})
    assert [c["province"] for c in calls] == ["Central", None]


def test_unknown_province_is_rejected():
    resp = _client().post(
        "/ask", json={"question": "Sigiriya", "province": "Mars"})
    assert resp.status_code == 422


def test_empty_question_is_rejected():
    assert _client().post("/ask", json={"question": ""}).status_code == 422


def test_missing_indexes_give_503():
    resp = _client(missing_index_search).post(
        "/ask", json={"question": "Sigiriya"})
    assert resp.status_code == 503
    assert "build_index" in resp.json()["detail"]


def test_search_returns_ranked_hits():
    resp = _client().post(
        "/search", json={"query": "Sigiriya", "k": 3, "province": "CEN"})
    assert resp.status_code == 200
    assert resp.json()[0]["chunk_id"] == "CEN-01-wikipedia-001"
    assert calls[-1] == {"query": "Sigiriya", "k": 3, "province": "Central"}


def test_search_rejects_blank_query():
    assert _client().post("/search", json={"query": "   "}).status_code == 422


def _offline_routes(monkeypatch):
    from app import main
    from app import route as rt

    places = {
        "CEN-01": rt.Stop(place_id="CEN-01", place_name="Temple of the Tooth",
                          province="Central", lat=7.2936, lon=80.6413),
        "CEN-05": rt.Stop(place_id="CEN-05", place_name="Sigiriya", province="Central",
                          lat=7.9570, lon=80.7603),
    }
    monkeypatch.setattr(main, "load_places", lambda: places)
    monkeypatch.setattr(main, "find_places", lambda text, p=None: rt.find_places(text, places))
    monkeypatch.setattr(main, "plan_route", rt.estimate_route)


def test_route_question_is_answered_by_the_route_tool(monkeypatch):
    _offline_routes(monkeypatch)
    body = _client().post("/ask", json={
        "question": "Plan a route from the Temple of the Tooth to Sigiriya"}).json()
    assert body["refused"] is False
    assert body["tool_calls"][0]["name"] == "plan_route"
    assert [s["place_id"] for s in body["route"]["stops"]] == ["CEN-01", "CEN-05"]
    assert "best driving order" in body["answer"]
    assert calls == []          # no document search for a route question


def test_ordinary_question_has_no_route(monkeypatch):
    _offline_routes(monkeypatch)
    body = _client().post("/ask", json={"question": "Where is Sigiriya?"}).json()
    assert body["route"] is None
    assert "plan_route" not in [t["name"] for t in body["tool_calls"]]


def test_route_endpoint_by_name_and_id(monkeypatch):
    _offline_routes(monkeypatch)
    resp = _client().post("/route", json={"places": ["CEN-01", "Sigiriya"]})
    assert resp.status_code == 200 and resp.json()["method"] == "estimate"
    bad = _client().post("/route", json={"places": ["Sigiriya", "Atlantis"]})
    assert bad.status_code == 422 and "Atlantis" in bad.json()["detail"]


def test_groq_failure_falls_back_to_quoting_the_documents():
    from app.main import get_answerer

    def broken_groq(*_args, **_kwargs):
        raise RuntimeError("GROQ_API_KEY is missing")

    client = _client()
    app.dependency_overrides[get_answerer] = lambda: broken_groq
    body = client.post("/ask", json={"question": "Where is Sigiriya?"}).json()
    assert body["refused"] is False
    assert "[1]" in body["answer"] and body["sources"][0]["n"] == 1
    assert body["tool_calls"][-1]["name"] == "extractive_backup"


def test_follow_up_is_rewritten_before_searching():
    from app.main import get_rewriter

    client = _client()
    app.dependency_overrides[get_rewriter] = lambda: (lambda q, h: "Is Sigiriya hard to climb?")
    body = client.post("/ask", json={
        "question": "Is it hard to climb?",
        "history": [{"role": "user", "content": "Tell me about Sigiriya"},
                    {"role": "assistant", "content": "Sigiriya is a rock fortress [1]."}],
    }).json()
    assert calls[-1]["query"] == "Is Sigiriya hard to climb?"
    assert body["tool_calls"][0]["name"] == "rewrite_question"
    assert body["tool_calls"][0]["result_summary"] == "Is Sigiriya hard to climb?"


def test_no_rewrite_without_history_and_failed_rewrite_is_ignored():
    from app.main import get_rewriter

    def must_not_run(q, h):
        raise AssertionError("rewrite called without history")

    client = _client()
    app.dependency_overrides[get_rewriter] = lambda: must_not_run
    client.post("/ask", json={"question": "Where is Sigiriya?"})
    assert calls[-1]["query"] == "Where is Sigiriya?"

    def broken(q, h):
        raise RuntimeError("Groq down")

    app.dependency_overrides[get_rewriter] = lambda: broken
    client.post("/ask", json={"question": "Sigiriya opening hours?",
                              "history": [{"role": "user", "content": "hi"}]})
    assert calls[-1]["query"] == "Sigiriya opening hours?"


def _offline_directions(monkeypatch):
    from app import directions, main
    from app import route as rt

    _offline_routes(monkeypatch)
    places = main.load_places()
    colombo = rt.Stop(place_id="START", place_name="Colombo", province="",
                      lat=6.9271, lon=79.8612)
    monkeypatch.setattr(directions, "load_places", lambda: places)
    monkeypatch.setattr(directions, "geocode",
                        lambda name: colombo if name.lower() == "colombo" else None)


def test_directions_asks_for_starting_point_then_routes(monkeypatch):
    _offline_directions(monkeypatch)
    client = _client()
    first = client.post("/ask", json={"question": "How do I get to Sigiriya?"}).json()
    assert first["refused"] is False and first["route"] is None
    assert first["tool_calls"][-1]["name"] == "ask_starting_point"
    assert "Where are you starting from?" in first["answer"]
    assert calls == []                      # no document search for this step

    history = [{"role": "user", "content": "How do I get to Sigiriya?"},
               {"role": "assistant", "content": first["answer"]}]
    second = client.post("/ask", json={"question": "I'm staying in Colombo",
                                       "history": history}).json()
    assert [s["place_name"] for s in second["route"]["stops"]] == ["Colombo", "Sigiriya"]
    assert [t["name"] for t in second["tool_calls"]] == ["find_location", "plan_route"]


def test_directions_with_from_routes_straight_away(monkeypatch):
    _offline_directions(monkeypatch)
    body = _client().post("/ask", json={
        "question": "How do I get to Sigiriya from Colombo?"}).json()
    assert [s["place_name"] for s in body["route"]["stops"]] == ["Colombo", "Sigiriya"]


def test_unknown_starting_point_asks_again(monkeypatch):
    _offline_directions(monkeypatch)
    client = _client()
    first = client.post("/ask", json={"question": "How do I get to Sigiriya?"}).json()
    history = [{"role": "user", "content": "How do I get to Sigiriya?"},
               {"role": "assistant", "content": first["answer"]}]
    body = client.post("/ask", json={"question": "Atlantis", "history": history}).json()
    assert body["route"] is None and "couldn't find" in body["answer"]
    assert "Where are you starting from?" in body["answer"]


def test_named_attraction_overrides_conflicting_sidebar(monkeypatch):
    _offline_routes(monkeypatch)
    hit = dict(HIT, place_id="CEN-05", chunk_id="CEN-05-wikipedia-001")
    unrelated = dict(HIT, place_id="NCP-02", chunk_id="NCP-02-official-098")
    seen = []

    def search(query, k, province):
        seen.append(province)
        return [unrelated, hit]

    monkeypatch.setattr(answer_module, "_generate_with_groq",
                        lambda *args: "Sigiriya is a rock fortress [1].")
    body = _client(search).post("/ask", json={
        "question": "What is special about Sigiriya?", "province": "NCP",
    }).json()
    assert seen == ["Central"]
    assert not body["refused"]
    assert body["sources"][0]["chunk_id"] == "CEN-05-wikipedia-001"


def test_general_discovery_keeps_sidebar():
    _client().post("/ask", json={"question": "What can I visit?", "province": "NCP"})
    assert calls[-1]["province"] == "North Central"


def test_sidebar_relative_question_uses_selected_region_not_history():
    from app.main import get_rewriter

    def wrong_rewrite(q, h):
        raise AssertionError("Sidebar-relative question must not be rewritten")

    client = _client()
    app.dependency_overrides[get_rewriter] = lambda: wrong_rewrite
    client.post("/ask", json={
        "question": "What can I visit in this region?", "province": "NCP",
        "history": [{"role": "assistant", "content": "A route to Sigiriya"}],
    })
    assert calls[-1]["query"] == "What can I visit in North Central?"
    assert calls[-1]["province"] == "North Central"
