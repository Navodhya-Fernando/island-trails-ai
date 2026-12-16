"""Shared data contracts for Island Trails.

Every part of the system (ingestion, search, answer generation, API, UI, evaluation)
uses these models, so the parts fit together. Do not rename or remove fields:
add a new optional field instead, and tell the team.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, HttpUrl

from app.route import Route

SourceType = Literal["wikipedia", "wikivoyage", "official", "pdf"]
DocFormat = Literal["html", "pdf"]

REFUSAL = "I could not find this in the documents."

PROVINCES: dict[str, str] = {
    "CEN": "Central",
    "NCP": "North Central",
    "STH": "Southern",
    "UVA": "Uva",
    "WST": "Western",
    "NWP": "North Western",
    "SAB": "Sabaragamuwa",
    "NTH": "Northern",
    "EST": "Eastern",
    "GEN": "General",  # documents not tied to one place (e.g. SLTDA reports)
}


class Chunk(BaseModel):
    """One searchable piece of text. One JSON object per line in data/processed/chunks.jsonl."""

    chunk_id: str = Field(..., examples=["CEN-01-wikipedia-003"])
    place_id: str = Field(..., examples=["CEN-01"])
    place_name: str = Field(..., examples=["Temple of the Tooth"])
    province: str = Field(..., examples=["Central"])
    source_type: SourceType
    source_url: HttpUrl
    title: str = Field(..., examples=["Temple of the Tooth"])
    section: str = Field(..., examples=["History", "page 12"])
    format: DocFormat
    date_downloaded: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$", examples=["2026-12-14"])
    text: str = Field(..., min_length=1)


class SearchHit(Chunk):
    """A chunk returned by search(): all chunk fields plus its score and rank (1 = best)."""

    score: float
    rank: int = Field(..., ge=1)


class Source(BaseModel):
    """A source cited in an answer. `n` matches the [n] marker in the answer text."""

    n: int = Field(..., ge=1)
    chunk_id: str
    place_name: str
    title: str
    section: str
    source_url: HttpUrl
    date_downloaded: str


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class AskRequest(BaseModel):
    """Body of POST /ask."""

    question: str = Field(..., min_length=1)
    history: list[ChatTurn] = Field(default_factory=list)
    province: str | None = None


class ToolCall(BaseModel):
    """One tool call made by the agent (empty for Checkpoint 1, used from Checkpoint 2)."""

    name: str
    arguments: dict = Field(default_factory=dict)
    result_summary: str = ""


class AskResponse(BaseModel):
    """Response of POST /ask. generate_answer() returns this without latency_ms.

    `route` is set only when the question asked for a route (see app/route.py);
    the UI draws it on a map.
    """

    answer: str
    refused: bool = False
    sources: list[Source] = Field(default_factory=list)
    tool_calls: list[ToolCall] = Field(default_factory=list)
    route: Route | None = None
    latency_ms: int | None = None
