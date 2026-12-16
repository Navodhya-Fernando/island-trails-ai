
"""Generate a province-level data quality report for Island Trails."""

import csv
import json
from collections import Counter
from pathlib import Path

from app.schemas import PROVINCES

ROOT = Path(__file__).resolve().parents[1]
PLACES_DIR = ROOT / "data" / "places"
CHUNKS_FILE = ROOT / "data" / "processed" / "chunks.jsonl"
INGEST_REPORT = ROOT / "data" / "processed" / "ingest_report.csv"
OUTPUT_FILE = ROOT / "eval" / "results" / "data_check.csv"

MIN_CHUNK_LENGTH = 200


def read_csv(path: Path) -> list[dict]:
    """Read a UTF-8 CSV file."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def load_chunks() -> list[dict]:
    """Load processed JSONL records."""
    with CHUNKS_FILE.open(encoding="utf-8") as file:
        return [
            json.loads(line)
            for line in file
            if line.strip()
        ]


def normalize_text(text: str) -> str:
    """Normalize whitespace and case for duplicate detection."""
    return " ".join(text.split()).casefold()


def build_report(chunks: list[dict]) -> list[dict]:
    """Calculate data quality metrics for each province."""
    text_counts = Counter(
        normalize_text(chunk["text"])
        for chunk in chunks
    )

    ingestion = {
        row["province"]: row
        for row in read_csv(INGEST_REPORT)
    }

    report = []

    for code, province in PROVINCES.items():
        province_chunks = [
            chunk for chunk in chunks
            if chunk["province"] == province
        ]

        places = {}
        if code != "GEN":
            places = {
                row["place_id"]: row["place_name"]
                for row in read_csv(PLACES_DIR / f"{code}.csv")
            }

        covered_ids = {
            chunk["place_id"]
            for chunk in province_chunks
        }

        missing_ids = sorted(places.keys() - covered_ids)
        covered_count = len(places.keys() & covered_ids)

        short_count = sum(
            len(chunk["text"].strip()) < MIN_CHUNK_LENGTH
            for chunk in province_chunks
        )

        duplicate_count = sum(
            text_counts[normalize_text(chunk["text"])] > 1
            for chunk in province_chunks
        )

        coverage = (
            round(covered_count / len(places) * 100, 2)
            if places else ""
        )

        ingest_row = ingestion.get(province, {})

        report.append({
            "province": province,
            "total_chunks": len(province_chunks),
            "short_chunks": short_count,
            "duplicate_text_chunks": duplicate_count,
            "expected_places": len(places),
            "covered_places": covered_count,
            "zero_chunk_places": len(missing_ids),
            "missing_place_ids": " | ".join(missing_ids),
            "missing_place_names": " | ".join(
                places[place_id] for place_id in missing_ids
            ),
            "coverage_percent": coverage,
            "failed_sources": ingest_row.get("failed", ""),
            "failed_urls": ingest_row.get("failed_urls", ""),
        })

    return report


def main() -> None:
    """Generate and save the data quality report."""
    chunks = load_chunks()
    report = build_report(chunks)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_FILE.open(
        "w", encoding="utf-8", newline=""
    ) as file:
        writer = csv.DictWriter(
            file, fieldnames=list(report[0])
        )
        writer.writeheader()
        writer.writerows(report)

    print("ISLAND TRAILS - DATA QUALITY REPORT")
    print("=" * 55)
    print(f"Total processed chunks: {len(chunks)}")
    print()

    for row in report:
        print(
            f"{row['province']}: "
            f"chunks={row['total_chunks']}, "
            f"short={row['short_chunks']}, "
            f"duplicates={row['duplicate_text_chunks']}, "
            f"missing places={row['zero_chunk_places']}, "
            f"failed sources={row['failed_sources']}"
        )

    print()
    print(f"Report saved: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
