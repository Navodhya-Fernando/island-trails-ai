
"""Tests for Groq-based answer generation."""

import app.llm.answer as answer_module
from app.llm.answer import generate_answer
from app.schemas import REFUSAL


def _hit(
    chunk_id: str,
    text: str,
    score: float = 3.0,
    place: str = "Sigiriya",
) -> dict:
    return {
        "chunk_id": chunk_id,
        "place_id": "CEN-01",
        "place_name": place,
        "province": "Central",
        "source_type": "wikipedia",
        "source_url": "https://en.wikipedia.org/wiki/Sigiriya",
        "title": place,
        "section": "History",
        "format": "html",
        "date_downloaded": "2026-12-14",
        "text": text,
        "score": score,
        "rank": 1,
    }


def test_answer_cites_each_source(monkeypatch):
    hits = [
        _hit(
            "CEN-01-wikipedia-001",
            "Sigiriya is an ancient rock fortress. It has gardens.",
        ),
        _hit(
            "CEN-01-wikipedia-002",
            "King Kashyapa built the Sigiriya fortress in the 5th century.",
        ),
    ]

    monkeypatch.setattr(
        answer_module,
        "_generate_with_groq",
        lambda *args, **kwargs: (
            "Sigiriya is an ancient rock fortress [1]. "
            "King Kashyapa built it in the 5th century [2]."
        ),
    )

    resp = generate_answer("Who built the Sigiriya fortress?", hits)

    assert not resp.refused
    assert "[1]" in resp.answer and "[2]" in resp.answer
    assert [source.n for source in resp.sources] == [1, 2]
    assert resp.sources[1].chunk_id == "CEN-01-wikipedia-002"
    assert "Kashyapa" in resp.answer


def test_no_hits_is_a_refusal():
    resp = generate_answer("Where is Sigiriya?", [])

    assert resp.refused
    assert resp.answer == REFUSAL
    assert resp.sources == []


def test_low_score_hits_are_ignored():
    resp = generate_answer(
        "Where is Sigiriya?",
        [_hit("x", "Sigiriya is in Matale.", score=-5.0)],
    )

    assert resp.refused
    assert resp.answer == REFUSAL


def test_model_refusal_is_returned(monkeypatch):
    hits = [_hit("x", "Sigiriya is a rock fortress.")]

    monkeypatch.setattr(
        answer_module,
        "_generate_with_groq",
        lambda *args, **kwargs: REFUSAL,
    )

    resp = generate_answer("Best pizza in Rome?", hits)

    assert resp.refused
    assert resp.answer == REFUSAL
    assert resp.sources == []


def test_at_most_three_sources(monkeypatch):
    hits = [
        _hit(f"c{i}", f"Sigiriya fact number {i}.")
        for i in range(6)
    ]

    monkeypatch.setattr(
        answer_module,
        "_generate_with_groq",
        lambda *args, **kwargs: (
            "First fact [1]. Second fact [2]. Third fact [3]."
        ),
    )

    resp = generate_answer("Tell me about Sigiriya", hits)

    assert not resp.refused
    assert len(resp.sources) == 3
    assert [source.n for source in resp.sources] == [1, 2, 3]


def test_uncited_sentence_is_dropped_not_shown(monkeypatch):
    hits = [_hit("x", "Sigiriya is a rock fortress.")]

    monkeypatch.setattr(
        answer_module,
        "_generate_with_groq",
        lambda *args, **kwargs: (
            "Sigiriya is a rock fortress [1]. It has gardens."
        ),
    )

    resp = generate_answer("Tell me about Sigiriya", hits)

    assert not resp.refused
    assert resp.answer == "Sigiriya is a rock fortress [1]."
    assert "gardens" not in resp.answer


def test_only_uncited_text_is_a_refusal(monkeypatch):
    hits = [_hit("x", "Sigiriya is a rock fortress.")]
    monkeypatch.setattr(answer_module, "_generate_with_groq",
                        lambda *args, **kwargs: "Sigiriya is lovely. It has gardens.")

    resp = generate_answer("Tell me about Sigiriya", hits)

    assert resp.refused and resp.answer == REFUSAL


def test_typical_model_formatting_is_accepted(monkeypatch):
    hits = [_hit("a", "Galle Fort has ramparts."), _hit("b", "It has a lighthouse.")]
    monkeypatch.setattr(answer_module, "_generate_with_groq", lambda *args, **kwargs: (
        "**What to see at Galle Fort**\n\n"
        "- Walk the ramparts at sunset [1].\n"
        "- Visit the lighthouse, which faces the ocean [1, 2].\n\n"
        "Enjoy your trip!"
    ))

    resp = generate_answer("What can I see at Galle Fort?", hits)

    assert not resp.refused
    assert "What to see" not in resp.answer and "Enjoy" not in resp.answer
    assert "- Walk the ramparts at sunset [1]." in resp.answer
    assert "[1][2]" in resp.answer and len(resp.sources) == 2


def test_invalid_citation_is_rejected(monkeypatch):
    hits = [_hit("x", "Sigiriya is a rock fortress.")]

    monkeypatch.setattr(
        answer_module,
        "_generate_with_groq",
        lambda *args, **kwargs: "Sigiriya is a fortress [2].",
    )

    resp = generate_answer("Tell me about Sigiriya", hits)

    assert resp.refused
    assert resp.answer == REFUSAL


def test_citations_after_punctuation_keep_the_claim(monkeypatch):
    hits = [_hit("a", "Visit Minneriya National Park."), _hit("b", "See Anuradhapura.")]
    monkeypatch.setattr(answer_module, "_generate_with_groq", lambda *args: (
        "- Visit Minneriya National Park. [1]\n"
        "2. See Anuradhapura. [2]\n"
        "These are popular destinations. [1, 2] Enjoy your trip."
    ))
    resp = generate_answer("What can I visit?", hits)
    assert not resp.refused
    assert "- Visit Minneriya National Park [1]." in resp.answer
    assert "2. See Anuradhapura [2]." in resp.answer
    assert "These are popular destinations [1][2]." in resp.answer
    assert "Enjoy" not in resp.answer


def test_citation_only_bullets_are_refused(monkeypatch):
    monkeypatch.setattr(answer_module, "_generate_with_groq",
                        lambda *args: "- [1]\n2. [1]\n[1]")
    resp = generate_answer("What can I visit?", [_hit("a", "Sigiriya is a fortress.")])
    assert resp.refused and resp.answer == REFUSAL
    assert not resp.sources


def test_orphan_citations_do_not_keep_uncited_lines(monkeypatch):
    monkeypatch.setattr(answer_module, "_generate_with_groq",
                        lambda *args: "Uncited text.\n[1]\nSigiriya is a fortress [1].")
    resp = generate_answer("What is Sigiriya?", [_hit("a", "Sigiriya is a fortress.")])
    assert resp.answer == "Sigiriya is a fortress [1]."


def test_full_width_citations_are_normalized(monkeypatch):
    hits = [_hit("a", "Sigiriya is a fortress."), _hit("b", "It has gardens.")]
    monkeypatch.setattr(answer_module, "_generate_with_groq", lambda *args, **kwargs: (
        "Sigiriya is a fortress 【1】. It has gardens. 【2】"
    ))
    resp = generate_answer("Tell me about Sigiriya", hits)
    assert not resp.refused
    assert resp.answer == "Sigiriya is a fortress [1]. It has gardens [2]."
    assert [source.n for source in resp.sources] == [1, 2]
