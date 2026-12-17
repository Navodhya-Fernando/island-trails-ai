"""Regression tests for the public conversational layer."""

from app.schemas import REFUSAL
from ui import guide
from ui.app import clean_history, respond
from ui.components import sources_html
from ui.messages import (
    ERROR_MESSAGES,
    ESTIMATE_PREFIX,
    EXCERPT_PREFIX,
    FALLBACK_REFUSAL,
    REFUSAL_TEXT,
    canonical_answer,
    present,
    social_reply,
)


def response(**kwargs):
    return {"answer": REFUSAL, "refused": True, "sources": [], "tool_calls": [], **kwargs}


def test_refusal_keeps_internal_contract():
    result = present("How many visitors entered?", response())
    assert result.state == "unavailable"
    assert result.answer == REFUSAL_TEXT
    assert canonical_answer(result.answer, "How many visitors entered?") == REFUSAL


def test_named_refusal_uses_known_place(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr("ui.messages.load_places", lambda: {
        "a": SimpleNamespace(place_name="Belilena Cave"),
    })
    question = "How many visitors entered Belilena Cave?"
    result = present(question, response())
    assert "Belilena Cave" in result.answer
    assert canonical_answer(result.answer, question) == REFUSAL


def test_errors_take_precedence_over_refusal():
    for code, message in ERROR_MESSAGES.items():
        result = present("Question", response(ui_error=True, ui_error_code=code))
        assert result.state == "error"
        assert result.answer == message


def test_fallback_distinguishes_excerpts_from_full_answer():
    tools = [{"name": "extractive_backup"}]
    result = present("Question", response(
        refused=False, answer="A cited excerpt [1].", sources=[{}], tool_calls=tools,
    ))
    assert result.answer.startswith(EXCERPT_PREFIX)
    assert canonical_answer(result.answer, "Question") == "A cited excerpt [1]."
    assert present("Question", response(tool_calls=tools)).answer == FALLBACK_REFUSAL


def test_social_intents_do_not_match_substantive_queries():
    assert social_reply("Hello!") is not None
    assert social_reply("Thank you.") is not None
    assert social_reply("What can you do?") is not None
    assert social_reply("Hello, tell me about Sigiriya") is None
    assert social_reply("Kandy") is None


def test_route_estimate_is_explicit_and_clarification_unchanged():
    answer = "Here's the best driving order:\n1. Colombo\n2. Kandy"
    for method, state in (("osrm", "route"), ("estimate", "estimate")):
        result = present("Route", response(refused=False, answer=answer, route={"method": method}))
        assert result.state == state
        assert "suggested driving route" in result.answer
        assert result.answer.startswith(ESTIMATE_PREFIX) == (method == "estimate")
    clarification = "Happy to help you get to **Sigiriya**! Where are you starting from?"
    result = present("Directions", response(
        refused=False, answer=clarification, tool_calls=[{"name": "ask_starting_point"}],
    ))
    assert result.state == "clarify"
    assert result.answer == clarification


def test_social_and_error_history_do_not_pollute_pending_route():
    clarification = "Happy to help you get to **Sigiriya**! Where are you starting from?"
    history = [
        {"role": "user", "content": "How do I get to Sigiriya?"},
        {"role": "assistant", "content": clarification},
        {"role": "user", "content": "Thanks"},
        {"role": "assistant", "content": social_reply("Thanks")},
        {"role": "user", "content": "Colombo"},
        {"role": "assistant", "content": ERROR_MESSAGES["connection"]},
    ]
    assert clean_history(history) == history[:2]


def test_refusal_history_stays_canonical():
    history = [{"role": "user", "content": "Unknown question"},
               {"role": "assistant", "content": REFUSAL_TEXT}]
    assert clean_history(history)[1]["content"] == REFUSAL


def test_sources_and_guide_match_response_state():
    assert "Looking for relevant" in sources_html([], state="searching")
    assert "not enough evidence" in sources_html([], state="unavailable")
    assert "straight lines" not in sources_html([], state="route")
    assert "not actual road directions" in sources_html([], state="estimate")
    assert "Response time" not in sources_html([], latency_ms=1000, state="error")
    assert 'data-pose="phone"' in guide.for_state("error")


def test_respond_preserves_retry_and_clears_stale_sources(monkeypatch):
    monkeypatch.setattr("ui.app.ask_backend", lambda request: response(
        ui_error=True, ui_error_code="connection",
    ))
    pending, final = list(respond("Tell me about Sigiriya", [], "ALL"))
    assert "Looking for relevant" in pending[2]
    assert pending[4] == ""
    assert final[0] == "Tell me about Sigiriya"
    assert final[1][-1]["content"] == ERROR_MESSAGES["connection"]
    assert clean_history(final[1]) == []


def test_greeting_does_not_call_backend(monkeypatch):
    def unexpected(_request):
        raise AssertionError("Greeting must not call backend")

    monkeypatch.setattr("ui.app.ask_backend", unexpected)
    (final,) = list(respond("Hello", [], "ALL"))
    assert final[1][-1]["content"] == social_reply("Hello")
    assert clean_history(final[1]) == []
