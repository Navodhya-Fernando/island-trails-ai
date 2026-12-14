"""FastAPI backend for Island Trails AI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from time import perf_counter

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.config import get_settings
from app.schemas import (
    REFUSAL,
    AskRequest,
    AskResponse,
    SearchHit,
    Source,
)
from app.search.hybrid import get_search_engine, search

settings = get_settings()


class SearchRequest(BaseModel):
    """Request body for the debug search endpoint."""

    query: str = Field(min_length=1)

    k: int = Field(
        default=5,
        ge=1,
        le=20,
    )

    province: str | None = None


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Load the search engine before serving requests."""

    application.state.search_engine = get_search_engine()

    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Document-based travel assistant for Sri Lanka.",
    lifespan=lifespan,
)


def make_source(
    hit: dict,
    number: int = 1,
) -> Source:
    """Convert a search hit into a citation source."""

    return Source(
        n=number,
        chunk_id=hit["chunk_id"],
        place_name=hit["place_name"],
        title=hit["title"],
        section=hit["section"],
        source_url=hit["source_url"],
        date_downloaded=hit["date_downloaded"],
    )


def make_refusal(
    latency_ms: int,
) -> AskResponse:
    """Return the exact shared refusal response."""

    return AskResponse(
        answer=REFUSAL,
        refused=True,
        sources=[],
        tool_calls=[],
        latency_ms=latency_ms,
    )


@app.get("/health")
def health() -> dict[str, str]:
    """Check whether the API is running."""

    return {"status": "ok"}


@app.post(
    "/search",
    response_model=list[SearchHit],
)
def debug_search(
    request: SearchRequest,
) -> list[dict]:
    """Return ranked document chunks for debugging."""

    query = request.query.strip()

    if not query:
        raise HTTPException(
            status_code=422,
            detail="Query must not be empty.",
        )

    return search(
        query=query,
        k=request.k,
        province=request.province,
    )


@app.post(
    "/ask",
    response_model=AskResponse,
)
def ask(
    request: AskRequest,
) -> AskResponse:
    """Return a temporary document-based answer."""

    start = perf_counter()

    question = request.question.strip()

    if not question:
        latency_ms = round(
            (perf_counter() - start) * 1000
        )

        return make_refusal(latency_ms)

    hits = search(
        query=question,
        k=settings.search_top_k,
        province=request.province,
    )

    if not hits:
        latency_ms = round(
            (perf_counter() - start) * 1000
        )

        return make_refusal(latency_ms)

    top_hit = hits[0]

    source = make_source(
        hit=top_hit,
        number=1,
    )

    answer = (
        "Retrieved document excerpt "
        "(temporary answer):\n\n"
        f"{top_hit['text'].strip()} [1]"
    )

    latency_ms = round(
        (perf_counter() - start) * 1000
    )

    return AskResponse(
        answer=answer,
        refused=False,
        sources=[source],
        tool_calls=[],
        latency_ms=latency_ms,
    )