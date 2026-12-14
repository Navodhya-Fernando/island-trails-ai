"""FastAPI backend for Island Trails.

Run (from the repo root, after building the search indexes):
    uvicorn app.main:app --reload

Endpoints:
    GET  /health  -> is the API up, and are the search indexes built?
    POST /ask     -> AskRequest in, AskResponse out: a cited answer, or the refusal
                     "I could not find this in the documents."

Search comes from app.search.hybrid.search (Imashi) and the answer from
app.llm.answer.generate_answer (Thivyashini). Both are FastAPI dependencies, so tests
(and later versions) can swap them without touching this file.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException

from app.llm.answer import generate_answer
from app.schemas import PROVINCES, AskRequest, AskResponse

ROOT = Path(__file__).resolve().parents[1]
INDEX_DIR = ROOT / "data" / "index"
TOP_K = 5

log = logging.getLogger("island_trails.api")

SearchFn = Callable[..., list[dict]]
AnswerFn = Callable[..., AskResponse]

app = FastAPI(
    title="Island Trails API",
    version="0.1.0",
    description="Answers questions about 70 Sri Lankan tourist places from our own documents, with sources.",
)


def get_search() -> SearchFn:
    """The hybrid search function (loaded on first use, then reused)."""
    from app.search.hybrid import search  # heavy imports (models) only when needed

    return search


def get_answerer() -> AnswerFn:
    return generate_answer


def province_name(value: str | None) -> str | None:
    """Accept a province code ("CEN") or name ("Central"); search filters on the name."""
    if value is None or not value.strip() or value.strip().lower() in {"all", "all provinces"}:
        return None
    value = value.strip()
    if value.upper() in PROVINCES:
        return PROVINCES[value.upper()]
    for name in PROVINCES.values():
        if name.casefold() == value.casefold():
            return name
    raise HTTPException(status_code=422, detail=f"Unknown province: {value}")


def indexes_ready() -> bool:
    return (INDEX_DIR / "bm25_index.json").exists() and (INDEX_DIR / "dense.faiss").exists()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "indexes_ready": indexes_ready()}


@app.post("/ask", response_model=AskResponse)
def ask(
    request: AskRequest,
    search: Annotated[SearchFn, Depends(get_search)],
    answer: Annotated[AnswerFn, Depends(get_answerer)],
) -> AskResponse:
    started = time.perf_counter()
    province = province_name(request.province)
    try:
        hits = search(request.question, k=TOP_K, province=province)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Search indexes are not built. Run: python -m app.search.build_index",
        ) from exc
    response = answer(request.question, hits, request.history)
    response.latency_ms = round((time.perf_counter() - started) * 1000)
    log.info("ask province=%s hits=%d refused=%s latency_ms=%d",
             province, len(hits), response.refused, response.latency_ms)
    return response
