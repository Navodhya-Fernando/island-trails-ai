
"""Automated validation tests for sample and processed chunk data."""

import json
from datetime import date
from pathlib import Path

import pytest

from app.schemas import Chunk

ROOT = Path(__file__).resolve().parents[1]

SAMPLE_FILE = ROOT / "data" / "sample" / "chunks_sample.jsonl"
PROCESSED_FILE = ROOT / "data" / "processed" / "chunks.jsonl"


@pytest.fixture(
    scope="module",
    params=[SAMPLE_FILE, PROCESSED_FILE],
    ids=["sample", "processed"],
)
def chunks(request: pytest.FixtureRequest) -> list[dict]:
    """Load chunks from each JSONL dataset."""
    file_path = request.param

    assert file_path.is_file(), f"Dataset not found: {file_path}"

    with file_path.open(encoding="utf-8") as file:
        records = [
            json.loads(line)
            for line in file
            if line.strip()
        ]

    assert records, f"Dataset is empty: {file_path}"
    return records


def test_required_fields(chunks: list[dict]) -> None:
    """Check that every chunk contains all required fields."""
    required_fields = {
        name
        for name, field in Chunk.model_fields.items()
        if field.is_required()
    }

    for chunk in chunks:
        missing = required_fields - chunk.keys()
        assert not missing, f"Missing fields: {missing}"


def test_chunk_schema(chunks: list[dict]) -> None:
    """Validate every chunk against the shared data contract."""
    for chunk in chunks:
        Chunk.model_validate(chunk)


def test_non_empty_text(chunks: list[dict]) -> None:
    """Check that chunk text is not empty or whitespace."""
    for chunk in chunks:
        assert chunk["text"].strip(), (
            f"Empty text in {chunk['chunk_id']}"
        )


def test_valid_dates(chunks: list[dict]) -> None:
    """Check that download dates are valid calendar dates."""
    for chunk in chunks:
        downloaded = chunk["date_downloaded"]
        parsed = date.fromisoformat(downloaded)

        assert parsed.isoformat() == downloaded, (
            f"Invalid date in {chunk['chunk_id']}"
        )
