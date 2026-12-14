"""Chunking: split a document's sections into contract chunks.

Each section is cleaned, split into sentences, and the sentences are packed into chunks
of about TARGET_CHARS characters. A chunk never cuts a sentence in half (unless one
sentence alone is longer than TARGET_CHARS), and each chunk starts with the last
sentence or two of the chunk before it (up to OVERLAP_CHARS), so a fact that spans a
chunk border can still be found. A very short last piece is folded into the chunk
before it.

Signature used by ingest/run.py (do not change):
    chunk_document(doc: dict, start: int = 1) -> list[dict]
returning dicts that match app.schemas.Chunk.
"""

from __future__ import annotations

import re

from ingest.clean import clean

TARGET_CHARS = 1200   # aim for chunks about this long (fits the reranker's 512 tokens)
OVERLAP_CHARS = 200   # sentences carried over from the previous chunk
MIN_CHARS = 250       # a last piece shorter than this is merged into the previous chunk
# Longest possible chunk: a full overlap plus one sentence that fills TARGET_CHARS.
MAX_CHARS = TARGET_CHARS + OVERLAP_CHARS + 1

# Words that end with a full stop but do not end a sentence.
_ABBREVIATIONS = {
    "st", "mt", "dr", "mr", "mrs", "ms", "prof", "no", "nos", "rs", "approx", "etc",
    "e.g", "i.e", "vs", "jr", "sr", "km", "c", "ca", "fig", "vol", "pp", "est", "inc",
    "ltd", "co", "a.d", "b.c", "bce", "ce", "a.m", "p.m", "jan", "feb", "mar", "apr",
    "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
}
# A sentence end: . ! or ? (plus closing quotes/brackets), then space, then a likely start.
_BOUNDARY = re.compile(r"[.!?][\"'”’)\]]*\s+(?=[\"'“‘(\[]?[A-Z0-9])")


def split_sentences(text: str) -> list[str]:
    """Split one paragraph into sentences, keeping abbreviations and initials together."""
    text = " ".join(text.split())
    if not text:
        return []
    sentences, begin = [], 0
    for match in _BOUNDARY.finditer(text):
        word = text[begin:match.start() + 1].rsplit(" ", 1)[-1].rstrip(".!?").lower()
        if text[match.start()] == "." and (word in _ABBREVIATIONS or re.fullmatch(r"[a-z]", word)):
            continue  # "Mt. Lavinia", "S. W. R. D. Bandaranaike"
        sentences.append(text[begin:match.end()].strip())
        begin = match.end()
    sentences.append(text[begin:].strip())
    return [s for s in sentences if s]


def _hard_split(sentence: str, size: int) -> list[str]:
    """Cut a sentence longer than `size` at word boundaries."""
    pieces, current = [], ""
    for word in sentence.split():
        while len(word) > size:  # a single huge token (e.g. a long URL)
            if current:
                pieces.append(current)
                current = ""
            pieces.append(word[:size])
            word = word[size:]
        if current and len(current) + 1 + len(word) > size:
            pieces.append(current)
            current = word
        else:
            current = f"{current} {word}" if current else word
    if current:
        pieces.append(current)
    return pieces


def _units(text: str) -> list[tuple[str, bool]]:
    """(sentence, starts_new_paragraph) for every sentence in the text."""
    units = []
    for para in text.split("\n"):
        for i, sentence in enumerate(split_sentences(para)):
            for j, piece in enumerate(_hard_split(sentence, TARGET_CHARS)):
                units.append((piece, i == 0 and j == 0))
    return units


def _render(units: list[tuple[str, bool]]) -> str:
    out = ""
    for k, (sentence, new_para) in enumerate(units):
        if k == 0:
            out = sentence
        else:
            out += ("\n" if new_para else " ") + sentence
    return out


def _overlap(units: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    """The last sentences of a chunk, up to OVERLAP_CHARS, to repeat at the next chunk's start."""
    tail: list[tuple[str, bool]] = []
    size = 0
    for sentence, new_para in reversed(units[1:]):  # never repeat the whole chunk
        if size + len(sentence) + 1 > OVERLAP_CHARS:
            break
        tail.insert(0, (sentence, new_para))
        size += len(sentence) + 1
    return tail


def split_text(text: str) -> list[str]:
    """Split cleaned text into overlapping, sentence-aligned pieces."""
    units = _units(text)
    if not units:
        return []
    pieces: list[list[tuple[str, bool]]] = []
    current: list[tuple[str, bool]] = []
    n_carried = 0                # leading units of `current` copied from the previous piece
    for unit in units:
        if current and len(_render([*current, unit])) > TARGET_CHARS:
            pieces.append(current)
            current = _overlap(current)
            n_carried = len(current)
        current.append(unit)
    # Fold a short last piece into the previous one when that stays within MAX_CHARS.
    if pieces and len(_render(current)) < MIN_CHARS:
        merged = pieces[-1] + current[n_carried:]
        if len(_render(merged)) <= MAX_CHARS:
            pieces[-1] = merged
            current = []
    if current:
        pieces.append(current)
    return [_render(p) for p in pieces]


def chunk_document(doc: dict, start: int = 1) -> list[dict]:
    """Return contract chunks for one document. `start` keeps chunk numbers unique per place + source type."""
    chunks, n = [], start
    for sec in doc["sections"]:
        for piece in split_text(clean(sec["text"])):
            chunks.append({
                "chunk_id": f"{doc['place_id']}-{doc['source_type']}-{n:03d}",
                "place_id": doc["place_id"],
                "place_name": doc["place_name"],
                "province": doc["province"],
                "source_type": doc["source_type"],
                "source_url": doc["source_url"],
                "title": doc["title"],
                "section": sec["section"],
                "format": doc["format"],
                "date_downloaded": doc["date_downloaded"],
                "text": piece,
            })
            n += 1
    return chunks
