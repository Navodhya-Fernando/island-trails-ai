"""Ingestion report: links, documents, words, chunks and failed links per province.

One row per province plus a TOTAL row, written to data/processed/ingest_report.csv.
Columns: links, failed, documents, pdf_documents, pdf_pages (pages with text kept),
words, chunks, places (places with at least one chunk), avg_chunk_words,
approx_pages (words / 500) and failed_urls.
"""

import csv
from collections import defaultdict
from pathlib import Path


def write_report(results: list[dict], docs: list[dict], chunks: list[dict], path: Path) -> list[dict]:
    rows: dict[str, dict] = defaultdict(lambda: {"links": 0, "failed": 0, "documents": 0, "pdf_documents": 0,
                                                 "pdf_pages": 0, "words": 0, "chunks": 0, "chunk_words": 0,
                                                 "places": set(), "failed_urls": []})
    for r in results:
        row = rows[r["province"]]
        row["links"] += 1
        if r["status"] != "ok":
            row["failed"] += 1
            row["failed_urls"].append(f"{r['place_id']} {r['url']} ({r['error']})")
    for d in docs:
        row = rows[d["province"]]
        row["documents"] += 1
        if d["format"] == "pdf":
            row["pdf_documents"] += 1
            row["pdf_pages"] += len(d["sections"])
        row["words"] += sum(len(s["text"].split()) for s in d["sections"])
    for c in chunks:
        row = rows[c["province"]]
        row["chunks"] += 1
        row["chunk_words"] += len(c["text"].split())
        row["places"].add(c["place_id"])

    out = []
    for prov in sorted(rows):
        r = rows[prov]
        out.append({"province": prov,
                    **{k: r[k] for k in ("links", "failed", "documents", "pdf_documents", "pdf_pages",
                                         "words", "chunks")},
                    "places": len(r["places"]),
                    "avg_chunk_words": round(r["chunk_words"] / r["chunks"]) if r["chunks"] else 0,
                    "approx_pages": round(r["words"] / 500), "failed_urls": " | ".join(r["failed_urls"])})
    total = {k: sum(o[k] for o in out) for k in ("links", "failed", "documents", "pdf_documents", "pdf_pages",
                                                 "words", "chunks", "places", "approx_pages")}
    total_chunk_words = sum(r["chunk_words"] for r in rows.values())
    total["avg_chunk_words"] = round(total_chunk_words / total["chunks"]) if total["chunks"] else 0
    out.append({"province": "TOTAL", **total, "failed_urls": ""})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    return out
