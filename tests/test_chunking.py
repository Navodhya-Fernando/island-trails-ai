"""Tests for ingest/chunk.py: sentence-aware sizes, overlap and the chunk contract."""

import itertools

from app.schemas import Chunk
from ingest.chunk import (
    MAX_CHARS,
    MIN_CHARS,
    TARGET_CHARS,
    chunk_document,
    split_sentences,
    split_text,
)


def _doc(sections: list[dict]) -> dict:
    return {
        "place_id": "CEN-01",
        "place_name": "Sigiriya",
        "province": "Central",
        "source_type": "wikipedia",
        "source_url": "https://en.wikipedia.org/wiki/Sigiriya",
        "title": "Sigiriya",
        "format": "html",
        "date_downloaded": "2026-12-14",
        "sections": sections,
    }


def _long_text(n: int = 40) -> str:
    return " ".join(
        f"Sentence number {i} describes the rock fortress and its frescoes in some detail."
        for i in range(n)
    )


def test_sentences_keep_abbreviations_and_initials():
    text = "Mt. Lavinia is near Colombo. It was named by S. W. R. D. Bandaranaike's era. Visit at 6 p.m. Today."
    assert split_sentences(text) == [
        "Mt. Lavinia is near Colombo.",
        "It was named by S. W. R. D. Bandaranaike's era.",
        "Visit at 6 p.m. Today.",
    ]


def test_sentences_split_on_question_and_exclamation():
    assert split_sentences("Is it open? Yes! Tickets cost Rs. 500.") == [
        "Is it open?", "Yes!", "Tickets cost Rs. 500.",
    ]


def test_short_text_is_one_chunk():
    assert split_text("Sigiriya is a rock fortress. It is in Matale District.") == [
        "Sigiriya is a rock fortress. It is in Matale District."
    ]


def test_empty_text_gives_no_chunks():
    assert split_text("") == []
    assert split_text("   \n  ") == []


def test_chunks_stay_within_size_and_end_on_sentences():
    pieces = split_text(_long_text())
    assert len(pieces) > 1
    for piece in pieces:
        assert len(piece) <= MAX_CHARS
        assert piece.endswith(".")
    assert all(len(p) <= TARGET_CHARS for p in pieces[:-1])


def test_next_chunk_starts_with_end_of_previous():
    pieces = split_text(_long_text())
    for before, after in itertools.pairwise(pieces):
        assert split_sentences(before)[-1] in after       # the overlap carries it over
        assert before.endswith(after[: after.index(split_sentences(before)[-1])].strip()
                               + " " + split_sentences(before)[-1])


def test_no_sentence_is_lost():
    text = _long_text()
    joined = " ".join(split_text(text))
    for sentence in split_sentences(text):
        assert sentence in joined


def test_short_tail_is_merged():
    text = _long_text(15) + " Short end."
    pieces = split_text(text)
    assert all(len(p) >= MIN_CHARS for p in pieces)
    assert pieces[-1].endswith("Short end.")


def test_very_long_sentence_is_cut_at_words():
    sentence = " ".join(["word"] * 1000) + "."
    pieces = split_text(sentence)
    assert len(pieces) > 1
    assert all(len(p) <= MAX_CHARS for p in pieces)
    assert all(not p.startswith(" ") and "wor d" not in p for p in pieces)


def test_paragraph_breaks_are_kept():
    pieces = split_text("First paragraph here.\nSecond paragraph here.")
    assert pieces == ["First paragraph here.\nSecond paragraph here."]


def test_chunk_document_numbers_and_contract():
    doc = _doc([
        {"section": "History", "text": _long_text() + " [12]"},
        {"section": "Location", "text": "Sigiriya is in the Matale District.[a]"},
    ])
    chunks = chunk_document(doc, start=5)
    assert chunks[0]["chunk_id"] == "CEN-01-wikipedia-005"
    ids = [c["chunk_id"] for c in chunks]
    assert len(ids) == len(set(ids))
    assert chunks[-1]["section"] == "Location"
    assert chunks[-1]["text"] == "Sigiriya is in the Matale District."
    for c in chunks:
        Chunk(**c)
        assert "[12]" not in c["text"]
