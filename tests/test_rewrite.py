"""Tests for follow-up question rewriting."""

import app.llm.rewrite as rewrite_module
from app.llm.rewrite import rewrite_question
from app.schemas import ChatTurn


def _history() -> list[ChatTurn]:
    return [
        ChatTurn(role="user", content="Where is Ella?"),
        ChatTurn(
            role="assistant",
            content="Ella is in Badulla District.",
        ),
    ]


def test_rewrite_follow_up_question(monkeypatch):
    monkeypatch.setattr(
        rewrite_module,
        "_rewrite_with_groq",
        lambda question, history: "What activities can visitors do in Ella?",
    )

    result = rewrite_question("What can I do there?", _history())

    assert result == "What activities can visitors do in Ella?"


def test_no_history_returns_original_question():
    question = "Where is Sigiriya?"

    result = rewrite_question(question)

    assert result == question


def test_empty_question_returns_original():
    question = "   "

    result = rewrite_question(question, _history())

    assert result == question


def test_groq_failure_returns_original_question(monkeypatch):
    def raise_error(question, history):
        raise RuntimeError("Groq API request failed.")

    monkeypatch.setattr(
        rewrite_module,
        "_rewrite_with_groq",
        raise_error,
    )

    question = "What can I do there?"
    result = rewrite_question(question, _history())

    assert result == question


def test_empty_rewrite_returns_original_question(monkeypatch):
    monkeypatch.setattr(
        rewrite_module,
        "_rewrite_with_groq",
        lambda question, history: "",
    )

    question = "What can I do there?"
    result = rewrite_question(question, _history())

    assert result == question