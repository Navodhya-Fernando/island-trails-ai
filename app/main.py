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
import re
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.config import get_settings
from app.directions import (
    ask_origin_text,
    destination_query,
    is_directions_question,
    origin_in_question,
    pending_destination,
    resolve_origin,
)
from app.llm.answer import generate_answer
from app.llm.extractive import extractive_answer
from app.llm.rewrite import rewrite_question
from app.route import (
    Route,
    describe,
    find_places,
    is_route_question,
    load_places,
    plan_route,
)
from app.schemas import (
    PROVINCES,
    AskRequest,
    AskResponse,
    ChatTurn,
    SearchHit,
    ToolCall,
)
from app.telemetry import (
    READY,
    answer_outcome,
    event,
    exception_fields,
    failure,
    hits_event,
    install_middleware,
    local_exporter,
    stage,
)

ROOT = Path(__file__).resolve().parents[1]
INDEX_DIR = ROOT / "data" / "index"

settings = get_settings()
log = logging.getLogger("island_trails.api")

SearchFn = Callable[..., list[dict]]
AnswerFn = Callable[..., AskResponse]
RewriteFn = Callable[[str, list[ChatTurn]], str]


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
    with local_exporter(enabled=settings.observability_enabled, port=settings.observability_port):
        READY.set(0)
        if indexes_ready():
            try:
                from app.search.hybrid import get_search_engine

                with stage("startup_search"):
                    get_search_engine()
                READY.set(1)
                log.info("search engine loaded")
            except Exception as exc:  # noqa: BLE001 - preserve API liveness if preload fails
                failure("SEARCH_PRELOAD_FAILED", **exception_fields(exc))
        try:
            yield
        finally:
            READY.set(0)


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Answers questions about 70 Sri Lankan tourist places from our own documents, with sources.",
    lifespan=lifespan,
)
install_middleware(app)


def get_search() -> SearchFn:
    """The hybrid search function (loaded on first use, then reused)."""
    from app.search.hybrid import search  # heavy imports (models) only when needed

    return search


def get_answerer() -> AnswerFn:
    return generate_answer


def get_rewriter() -> RewriteFn:
    """Follow-up rewriter (Groq). Tests override this dependency."""
    return rewrite_question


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
        with stage("retrieval"):
            hits = search(query, k=k, province=province)
        READY.set(1)
        return hits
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
    with stage("route"):
        route = plan_route(stops)       # always starts at stops[0]
    event("route_result", method=route.method, stop_count=len(route.stops))
    summary = (f"{len(route.stops)} stops, {route.distance_km:g} km, "
               f"{round(route.duration_min)} min ({route.method})")
    return AskResponse(
        answer=describe(route),
        tool_calls=[ToolCall(name="plan_route",
                             arguments={"places": [s.place_name for s in stops]},
                             result_summary=summary)],
        route=route,
    )


def _directions_answer(start_text: str, destinations: list) -> AskResponse:
    """Route from what the traveller typed (a town, an area, one of our places)."""
    with stage("geocode"):
        start, how = resolve_origin(start_text)
    destination = destinations[-1]
    if start is None:
        return AskResponse(
            # the question stays on its own line so the next reply is still read as a start
            answer=("I couldn't find that starting point in Sri Lanka. "
                    "Try the nearest town or a more specific location.\n\n"
                    + ask_origin_text(destination)),
            tool_calls=[ToolCall(name="find_location", arguments={"text": start_text},
                                 result_summary="not found in Sri Lanka")],
        )
    stops = [d for d in destinations if d.place_id != start.place_id]
    if not stops:
        return AskResponse(answer=f"You're already at **{destination.place_name}**! Enjoy it.")
    response = _route_answer([start, *stops])
    response.tool_calls.insert(0, ToolCall(
        name="find_location", arguments={"text": start_text},
        result_summary=f"{start.place_name} ({how}): {start.lat:.4f}, {start.lon:.4f}"))
    return response


@app.post("/route", response_model=Route)
def route(request: RouteRequest) -> Route:
    """Best driving order between the given places, starting at the first one."""
    stops = _resolve_places(request.places)
    if len(stops) < 2:
        raise HTTPException(status_code=422, detail="A route needs at least two different places.")
    with stage("route"):
        result = plan_route(stops)
    event("route_result", method=result.method, stop_count=len(result.stops))
    return result


def _standalone_question(request: AskRequest, rewrite: RewriteFn) -> tuple[str, list[ToolCall]]:
    """Rewrite a follow-up ("how do I get there?") into a standalone question."""
    question = request.question
    if not request.history:
        return question, []
    # A named attraction is normally self-contained unless the question also
    # refers to earlier context (e.g. 'compare it with Sigiriya').
    if find_places(question) and not re.search(
        r"\b(it|there|they|them|that|this|those|these|previous|other|else|nearby|same)\b",
        question, re.IGNORECASE,
    ):
        return question, []
    try:
        with stage("rewrite"):
            standalone = (rewrite(question, request.history) or "").strip()
    except Exception as exc:  # noqa: BLE001 - a failed rewrite must not stop the answer
        failure("REWRITE_FAILED", **exception_fields(exc))
        return question, []
    if not standalone or standalone == question.strip():
        return question, []
    return standalone, [ToolCall(name="rewrite_question", arguments={"question": question},
                                 result_summary=standalone)]


@app.post("/ask", response_model=AskResponse)
def ask(
    request: AskRequest,
    search: Annotated[SearchFn, Depends(get_search)],
    answer: Annotated[AnswerFn, Depends(get_answerer)],
    rewrite: Annotated[RewriteFn, Depends(get_rewriter)],
) -> AskResponse:
    started = time.perf_counter()
    province = province_name(request.province)

    # 1. Guide Aiya asked "where are you starting from?": this message is the answer.
    destination = pending_destination(request.history)
    if destination is not None:
        response = _directions_answer(request.question, [destination])
        response.latency_ms = round((time.perf_counter() - started) * 1000)
        answer_outcome(response)
        return response

    # Resolve sidebar-relative discovery without letting older route history
    # rewrite the selected region into an unrelated attraction.
    if province and re.search(r"\bthis (?:region|province)\b", request.question, re.IGNORECASE):
        question = re.sub(r"\bthis (?:region|province)\b", province, request.question, flags=re.IGNORECASE)
        tool_calls = []
    else:
        question, tool_calls = _standalone_question(request, rewrite)

    # 2. "How do I get to Sigiriya?" -> ask where they start, or route straight away
    #    when the question already says "from ...".
    if is_directions_question(question):
        targets = find_places(destination_query(question))
        if targets:
            start = origin_in_question(question)
            if start:
                response = _directions_answer(start, targets)
            else:
                response = AskResponse(
                    answer=ask_origin_text(targets[-1]),
                    tool_calls=[ToolCall(name="ask_starting_point",
                                         arguments={"destination": targets[-1].place_name},
                                         result_summary="asked where the traveller starts")],
                )
            response.tool_calls = tool_calls + response.tool_calls
            response.latency_ms = round((time.perf_counter() - started) * 1000)
            answer_outcome(response)
            return response

    if is_route_question(question):
        stops = find_places(question)
        if len(stops) >= 2:
            response = _route_answer(stops)
            response.tool_calls = tool_calls + response.tool_calls
            response.latency_ms = round((time.perf_counter() - started) * 1000)
            answer_outcome(response)
            log.info("ask route stops=%d method=%s", len(stops), response.route.method)
            return response

    # The sidebar guides discovery; an explicitly named attraction takes
    # precedence when it conflicts with that default. Routing already works
    # across provinces. Keep explicit province wording in the question intact.
    targets = find_places(question)
    target_provinces = {s.province for s in targets if s.province}
    conflict = bool(province and target_provinces - {province})
    if conflict:
        effective = next(iter(target_provinces)) if len(target_provinces) == 1 else None
        log.info("region_override selected=%s effective=%s targets=%s", province, effective,
                 [s.place_id for s in targets])
    else:
        effective = province
    event("retrieval_scope", selected=province, effective=effective,
          targets=[s.place_id for s in targets], conflict=conflict)
    hits = _run_search(search, question, settings.search_top_k, effective)
    if conflict:
        # Avoid incidental mentions from unrelated attractions in a conflicting
        # scope. If evidence is missing, refuse rather than invent an answer.
        target_ids = {s.place_id for s in targets}
        hits = [hit for hit in hits if hit.get("place_id") in target_ids]
    hits_event("selected_hits", hits)
    try:
        with stage("answer"):
            response = answer(question, hits, request.history)
    except Exception as exc:  # noqa: BLE001 - keep the existing extractive fallback
        failure("EXTRACTIVE_FALLBACK", **exception_fields(exc))
        with stage("extractive"):
            response = extractive_answer(question, hits, request.history)
        tool_calls.append(ToolCall(name="extractive_backup", arguments={},
                                   result_summary="Groq was unavailable, so the answer "
                                                  "quotes the documents directly"))
    response.tool_calls = tool_calls + response.tool_calls
    response.latency_ms = round((time.perf_counter() - started) * 1000)
    answer_outcome(response)
    log.info("ask province=%s hits=%d refused=%s latency_ms=%d",
             province, len(hits), response.refused, response.latency_ms)
    return response
