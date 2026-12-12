"""Run the whole ingestion pipeline with one command.

    python -m ingest.run                 # all provinces -> data/processed/chunks.jsonl + report
    python -m ingest.run --sample        # 6 well-known places -> data/sample/chunks_sample.jsonl
    python -m ingest.run --provinces CEN,NWP
    python -m ingest.run --refresh       # download everything again (ignore the cache)
    python -m ingest.run --offline       # skip downloading; rebuild chunks from data/raw

Steps: read data/places/*.csv -> download (cached) -> extract sections -> clean + chunk
-> check every chunk against app.schemas.Chunk -> write JSONL + ingestion report.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # optional: only needed for SCRAPER_USER_AGENT in .env
    def load_dotenv(*_a, **_k):
        return False
from pydantic import ValidationError

from app.schemas import Chunk
from ingest import fetch
from ingest.chunk import chunk_document
from ingest.extract import extract
from ingest.report import write_report

ROOT = Path(__file__).resolve().parents[1]
OUT_CHUNKS = ROOT / "data" / "processed" / "chunks.jsonl"
OUT_REPORT = ROOT / "data" / "processed" / "ingest_report.csv"
SAMPLE_OUT = ROOT / "data" / "sample" / "chunks_sample.jsonl"
SAMPLE_PLACES = ["CEN-01", "CEN-05", "NCP-01", "STH-01", "UVA-01", "NWP-01"]
SAMPLE_MAX_PER_PLACE = 10


def build_chunks(results: list[dict]) -> tuple[list[dict], list[dict], list[str]]:
    docs, chunks, problems = [], [], []
    counters: Counter = Counter()
    for res in results:
        try:
            doc = extract(res)
        except Exception as exc:  # one bad page must not stop the whole run
            problems.append(f"extract failed {res['place_id']} {res['url']}: {type(exc).__name__}: {exc}")
            continue
        if not doc:
            if res["status"] == "ok":
                problems.append(f"no usable text {res['place_id']} {res['url']}")
            continue
        docs.append(doc)
        key = (doc["place_id"], doc["source_type"])
        new = chunk_document(doc, start=counters[key] + 1)
        counters[key] += len(new)
        for c in new:
            try:
                Chunk(**c)
                chunks.append(c)
            except ValidationError as exc:
                problems.append(f"invalid chunk {c.get('chunk_id')}: {exc.errors()[0]['msg']}")
    return docs, chunks, problems


def main() -> None:
    ap = argparse.ArgumentParser(description="Island Trails ingestion pipeline")
    ap.add_argument("--sample", action="store_true", help="only 6 places, write the development sample")
    ap.add_argument("--provinces", default="", help="comma-separated prefixes, e.g. CEN,NWP")
    ap.add_argument("--refresh", action="store_true", help="ignore the download cache")
    ap.add_argument("--offline", action="store_true", help="use data/raw/manifest.jsonl, no downloads")
    args = ap.parse_args()
    load_dotenv(ROOT / ".env")
    t0 = time.time()

    if args.offline:
        results = [json.loads(line) for line in fetch.MANIFEST.read_text(encoding="utf-8").splitlines() if line]
    else:
        prefixes = {p.strip().upper() for p in args.provinces.split(",") if p.strip()} or None
        if args.sample:
            prefixes = {p.split("-")[0] for p in SAMPLE_PLACES}
        links = fetch.read_sources(prefixes)
        if args.sample:
            links = [link for link in links if link.place_id in SAMPLE_PLACES]
        shared = getattr(fetch.read_sources, "shared", {})
        print(f"Downloading {len(links)} unique links ({len(shared)} pages are listed under more than one place "
              f"and kept once) ...")
        results = [asdict(r) for r in fetch.fetch_all(links, refresh=args.refresh)]

    docs, chunks, problems = build_chunks(results)

    if args.sample:
        per_place: dict[str, list] = defaultdict(list)
        for c in chunks:
            if len(per_place[c["place_id"]]) < SAMPLE_MAX_PER_PLACE:
                per_place[c["place_id"]].append(c)
        chunks = [c for place in SAMPLE_PLACES for c in per_place.get(place, [])]
        out = SAMPLE_OUT
    else:
        out = OUT_CHUNKS
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for c in chunks:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")

    report = write_report(results, docs, chunks, OUT_REPORT if not args.sample else out.with_name("ingest_report_sample.csv"))
    total = report[-1]
    print("\n=== Ingestion summary ===")
    print(f"links {total['links']} | failed {total['failed']} | documents {total['documents']} "
          f"(PDF {total['pdf_documents']}, {total['pdf_pages']} pages) | words {total['words']:,} "
          f"(~{total['approx_pages']} pages) | chunks {len(chunks)}")
    for row in report[:-1]:
        print(f"  {row['province']:<15} docs {row['documents']:>3}  chunks {row['chunks']:>4}  failed {row['failed']}")
    if problems:
        print(f"\n{len(problems)} problems (first 15):")
        for p in problems[:15]:
            print("  -", p)
    print(f"\nWrote {out.relative_to(ROOT)} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
