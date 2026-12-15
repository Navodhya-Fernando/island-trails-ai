"""FastAPI backend for Island Trails.

Run (from the repo root, after building the search indexes):
    uvicorn app.main:app --reload

Endpoints:
    GET  /health  -> is the API up, and are the search indexes built?
    POST /search  -> debug: the ranked chunks for a query (no answer generation)
    POST /ask     -> AskRequest in, AskResponse out: a cited answer, or the refusal
                     "I could not find this in the documents." A route question that
                     names two or more of our places is answered by the route tool.
    POST /route   -> the best driving order between places (OSRM, with an offline estimate)

Search comes from app.search.hybrid.search and the answer from
app.llm.answer.generate_answer. Both are FastAPI dependencies, so tests (and later
versions) can swap them without touching this file. Settings come from app/config.py.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.config import get_settings
from app.llm.answer import generate_answer
from app.route import (
    Route,
    describe,
    find_places,
    is_route_question,
    load_places,
    plan_route,
)
from app.schemas import PROVINCES, AskRequest, AskResponse, SearchHit, ToolCall

ROOT = Path(__file__).resolve().parents[1]
INDEX_DIR = ROOT / "data" / "index"

settings = get_settings()
log = logging.getLogger("island_trails.api")

SearchFn = Callable[..., list[dict]]
AnswerFn = Callable[..., AskResponse]


class SearchRequest(BaseModel):
    """Request body for the debug search endpoint."""

    query: str = Field(min_length=1)
    k: int = Field(default=5, ge=1, le=20)
    province: str | None = None


class RouteRequest(BaseModel):
    """Places by id (e.g. "CEN-05") or by name (e.g. "Sigiriya"), first one is the start."""

    places: list[str] = Field(min_length=2, max_length=8)


def indexes_ready() -> bool:
    return (INDEX_DIR / "bm25_index.json").exists() and (INDEX_DIR / "dense.faiss").exists()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Load the search models once at startup, so the first question is not slow.

    Skipped when the indexes are not built yet; /ask then answers with a clear 503.
    """
    if indexes_ready():
        try:
            from app.search.hybrid import get_search_engine

            get_search_engine()
            log.info("search engine loaded")
        except Exception:  # the API must still start; /ask then reports the problem
            log.exception("could not preload the search engine")
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Answers questions about 70 Sri Lankan tourist places from our own documents, with sources.",
    lifespan=lifespan,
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


def _run_search(search: SearchFn, query: str, k: int, province: str | None) -> list[dict]:
    try:
        return search(query, k=k, province=province)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Search indexes are not built. Run: python -m app.search.build_index",
        ) from exc


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "indexes_ready": indexes_ready()}


@app.post("/search", response_model=list[SearchHit])
def debug_search(
    request: SearchRequest,
    search: Annotated[SearchFn, Depends(get_search)],
) -> list[dict]:
    """Return the ranked document chunks for a query (for debugging and evaluation)."""
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Query must not be empty.")
    return _run_search(search, query, request.k, province_name(request.province))


def _resolve_places(names: list[str]) -> list:
    places = load_places()
    stops, unknown = [], []
    for name in names:
        stop = places.get(name.strip().upper()) or next(iter(find_places(name, places)), None)
        if stop is None:
            unknown.append(name)
        elif stop not in stops:
            stops.append(stop)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown place(s): {', '.join(unknown)}")
    return stops


def _route_answer(stops: list) -> AskResponse:
    route = plan_route(stops)
    summary = (f"{len(route.stops)} stops, {route.distance_km:g} km, "
               f"{round(route.duration_min)} min ({route.method})")
    return AskResponse(
        answer=describe(route),
        tool_calls=[ToolCall(name="plan_route",
                             arguments={"places": [s.place_name for s in stops]},
                             result_summary=summary)],
        route=route,
    )


@app.post("/route", response_model=Route)
def route(request: RouteRequest) -> Route:
    """Best driving order between the given places, starting at the first one."""
    stops = _resolve_places(request.places)
    if len(stops) < 2:
        raise HTTPException(status_code=422, detail="A route needs at least two different places.")
    return plan_route(stops)


@app.post("/ask", response_model=AskResponse)
def ask(
    request: AskRequest,
    search: Annotated[SearchFn, Depends(get_search)],
    answer: Annotated[AnswerFn, Depends(get_answerer)],
) -> AskResponse:
    started = time.perf_counter()
    if is_route_question(request.question):
        stops = find_places(request.question)
        if len(stops) >= 2:
            response = _route_answer(stops)
            response.latency_ms = round((time.perf_counter() - started) * 1000)
            log.info("ask route stops=%d method=%s", len(stops), response.route.method)
            return response
    province = province_name(request.province)
    hits = _run_search(search, request.question, settings.search_top_k, province)
    response = answer(request.question, hits, request.history)
    response.latency_ms = round((time.perf_counter() - started) * 1000)
    log.info("ask province=%s hits=%d refused=%s latency_ms=%d",
             province, len(hits), response.refused, response.latency_ms)
    return response
