"""Backup answerer: quotes the best-matching sentences from the search hits, with citations.

Used by the API only when the Groq answerer (app/llm/answer.py) cannot run, e.g. no
GROQ_API_KEY, no internet, or a Groq error, so a question still gets a cited answer
instead of an error. Same contract as generate_answer: every sentence ends with a [n]
that matches sources[n-1], or the standard refusal.
"""

from __future__ import annotations

import os
import re

from app.schemas import REFUSAL, AskResponse, ChatTurn, Source

# A hit is used only when the reranker is fairly sure it is relevant. The cross-encoder
# (ms-marco MiniLM) gives raw scores: above 0 means "relevant". Tune with real questions.
MIN_SCORE = float(os.getenv("ANSWER_MIN_SCORE", "0.0"))
MAX_SOURCES = 3            # cite at most this many chunks
SENTENCES_PER_SOURCE = 2   # copy at most this many sentences from each chunk

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "to", "of", "in", "on", "at", "for",
    "and", "or", "it", "its", "this", "that", "what", "which", "who", "whom", "where", "when",
    "why", "how", "do", "does", "did", "can", "could", "i", "me", "my", "we", "you", "your",
    "there", "about", "from", "with", "by", "as", "any", "some", "tell", "much", "many",
    "should", "would", "will", "visit", "sri", "lanka",
}
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


def _terms(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if w not in _STOPWORDS and len(w) > 1}


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(" ".join(text.split())) if s.strip()]


def refusal() -> AskResponse:
    return AskResponse(answer=REFUSAL, refused=True, sources=[])


def _best_sentences(question_terms: set[str], text: str) -> list[str]:
    """The sentences of a chunk that share the most words with the question, in text order."""
    sentences = _sentences(text)
    scored = [(len(question_terms & _terms(s)), i) for i, s in enumerate(sentences)]
    top = sorted((x for x in scored if x[0] > 0), key=lambda x: (-x[0], x[1]))[:SENTENCES_PER_SOURCE]
    return [sentences[i] for _, i in sorted(top, key=lambda x: x[1])]


def extractive_answer(
    question: str,
    hits: list[dict],
    history: list[ChatTurn] | None = None,
) -> AskResponse:
    """Build a cited answer from search hits (best first), or refuse.

    `history` is accepted for the same signature as generate_answer but not used.
    """
    question_terms = _terms(question)
    if not question_terms:
        return refusal()

    parts: list[str] = []
    sources: list[Source] = []
    for hit in hits:
        if len(sources) == MAX_SOURCES:
            break
        if float(hit.get("score", 0.0)) < MIN_SCORE:
            continue
        picked = _best_sentences(question_terms, hit["text"])
        if not picked:
            continue
        n = len(sources) + 1
        sources.append(Source(
            n=n,
            chunk_id=hit["chunk_id"],
            place_name=hit["place_name"],
            title=hit["title"],
            section=hit["section"],
            source_url=hit["source_url"],
            date_downloaded=hit["date_downloaded"],
        ))
        parts.append(" ".join(picked) + f" [{n}]")

    if not sources:
        return refusal()
    return AskResponse(answer="\n\n".join(parts), refused=False, sources=sources)
