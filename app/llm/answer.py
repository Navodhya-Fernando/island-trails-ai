
"""Generate grounded answers from retrieved documents using Groq."""

from __future__ import annotations

import logging
import os
import re

from groq import APIError

from app.config import get_settings
from app.llm.client import get_groq_client
from app.llm.prompts import SYSTEM_PROMPT, build_user_prompt
from app.schemas import REFUSAL, AskResponse, ChatTurn, Source

MIN_SCORE = float(os.getenv("ANSWER_MIN_SCORE", "0.0"))
MAX_SOURCES = 3

_CITATION_PATTERN = re.compile(r"\[(\d+)\]")
_CITATION_LIST = re.compile(r"\[(\d+(?:\s*[,;]\s*\d+)+)\]")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_LIST_PREFIX = re.compile(r"^\s*(?:[-*+\u2022]|\d+[.)])\s+")
_POST_PUNCTUATION_CITATIONS = re.compile(r"([.!?])[ \t]+(\[\d+\](?:[ \t]*\[\d+\])*)")

log = logging.getLogger("island_trails.answer")


def refusal() -> AskResponse:
    """Return the standard refusal response."""
    return AskResponse(
        answer=REFUSAL,
        refused=True,
        sources=[],
    )


def _generate_with_groq(
    question: str,
    hits: list[dict],
    history: list[ChatTurn] | None = None,
) -> str:
    """Generate an answer using Groq and the retrieved documents."""
    settings = get_settings()
    client = get_groq_client()

    user_prompt = build_user_prompt(question, hits, history)

    try:
        response = client.chat.completions.create(
            model=settings.groq_model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            max_completion_tokens=1024,
        )
    except APIError as exc:
        raise RuntimeError(f"Groq API request failed: {exc}") from exc

    answer = response.choices[0].message.content

    if not answer:
        raise RuntimeError("Groq returned an empty response.")

    return answer.strip()


def _normalize_citations(answer: str) -> str:
    """Write "[1, 2]" and "[1;2]" as "[1][2]"."""
    answer = _CITATION_LIST.sub(
        lambda m: "".join(f"[{n.strip()}]" for n in re.split(r"[,;]", m.group(1))),
        answer,
    )
    # Keep citations with their preceding sentence, even if the model puts
    # them after the punctuation. Never attach citations across line breaks.
    return _POST_PUNCTUATION_CITATIONS.sub(
        lambda m: f" {m.group(2)}{m.group(1)}", answer,
    )


def _has_claim(part: str) -> bool:
    """Reject citation-only lines, list markers and punctuation."""
    text = _CITATION_PATTERN.sub("", _LIST_PREFIX.sub("", part))
    return any(char.isalpha() for char in text)


def _keep_cited_sentences(answer: str, document_count: int) -> str:
    """Drop every sentence (or line) without a valid citation, keep the rest.

    Models often add an uncited heading or linking sentence; removing it keeps
    every remaining fact cited without throwing away a good answer. Citations to
    documents that were not provided are removed too.
    """

    def valid(m: re.Match[str]) -> str:
        return m.group(0) if 1 <= int(m.group(1)) <= document_count else ""

    kept_lines = []
    for line in answer.splitlines():
        prefix = _LIST_PREFIX.match(line)
        content = _LIST_PREFIX.sub("", line)
        kept = [
            part.strip()
            for part in _SENTENCE_SPLIT.split(_CITATION_PATTERN.sub(valid, content))
            if _CITATION_PATTERN.search(part) and _has_claim(part)
        ]
        if kept:
            body = " ".join(kept)
            if prefix:
                body = prefix.group(0).strip() + " " + body
            kept_lines.append(body)
        elif kept_lines and kept_lines[-1] != "":
            kept_lines.append("")           # keep paragraph breaks
    return "\n".join(kept_lines).strip()


def _all_sentences_cited(answer: str) -> bool:
    """Check that every sentence contains at least one citation."""
    parts = [
        part.strip()
        for line in answer.splitlines()
        for part in _SENTENCE_SPLIT.split(_LIST_PREFIX.sub("", line))
        if part.strip()
    ]
    return bool(parts) and all(
        _CITATION_PATTERN.search(part) and _has_claim(part) for part in parts
    )


def _valid_citations(answer: str, document_count: int) -> bool:
    """Check that citations refer only to provided documents."""
    citations = _CITATION_PATTERN.findall(answer)

    if not citations:
        return False

    return all(
        1 <= int(number) <= document_count
        for number in citations
    )


def _select_hits(hits: list[dict]) -> list[dict]:
    """Select the highest-ranked relevant document chunks."""
    eligible_hits = [
        hit
        for hit in hits
        if float(hit.get("score", 0.0)) >= MIN_SCORE
    ]

    return eligible_hits[:MAX_SOURCES]


def _finalize_citations(
    answer: str,
    hits: list[dict],
) -> tuple[str, list[Source]] | None:
    """Validate citations, renumber them, and build matching sources."""
    if not _all_sentences_cited(answer):
        return None

    citation_numbers = _CITATION_PATTERN.findall(answer)

    if not citation_numbers:
        return None

    numbers = {int(number) for number in citation_numbers}

    if any(number < 1 or number > len(hits) for number in numbers):
        return None

    ordered_numbers = sorted(numbers)

    new_numbers = {
        old_number: new_number
        for new_number, old_number in enumerate(ordered_numbers, start=1)
    }

    def replace_citation(match: re.Match[str]) -> str:
        old_number = int(match.group(1))
        return f"[{new_numbers[old_number]}]"

    final_answer = _CITATION_PATTERN.sub(
        replace_citation,
        answer,
    )

    sources = [
        Source(
            n=new_number,
            chunk_id=hits[old_number - 1]["chunk_id"],
            place_name=hits[old_number - 1]["place_name"],
            title=hits[old_number - 1]["title"],
            section=hits[old_number - 1]["section"],
            source_url=hits[old_number - 1]["source_url"],
            date_downloaded=hits[old_number - 1]["date_downloaded"],
        )
        for new_number, old_number in enumerate(ordered_numbers, start=1)
    ]

    return final_answer, sources


def generate_answer(
    question: str,
    hits: list[dict],
    history: list[ChatTurn] | None = None,
) -> AskResponse:
    """Generate a grounded, cited answer using Groq, or refuse."""
    selected_hits = _select_hits(hits)

    if not selected_hits:
        log.info("answer_refusal reason=%s hits=%d", "LOW_RELEVANCE_SCORE" if hits else "NO_RETRIEVAL_HITS", len(hits))
        return refusal()

    generated_answer = _generate_with_groq(
        question,
        selected_hits,
        history,
    )

    if REFUSAL.rstrip(".").lower() in generated_answer.lower() and len(generated_answer) < 120:
        log.info("answer_refusal reason=LLM_REFUSAL")
        return refusal()

    cleaned_answer = _keep_cited_sentences(
        _normalize_citations(generated_answer), len(selected_hits)
    )

    if not _valid_citations(cleaned_answer, len(selected_hits)):
        log.warning("answer_refusal reason=NO_VALID_CITATIONS selected_hits=%d", len(selected_hits))
        return refusal()

    result = _finalize_citations(
        cleaned_answer,
        selected_hits,
    )

    if result is None:
        log.warning("answer_refusal reason=CITATION_VALIDATION_FAILED")
        return refusal()

    final_answer, sources = result

    return AskResponse(
        answer=final_answer,
        refused=False,
        sources=sources,
    )
