"""Tests for ingest/report.py."""

import csv

from ingest.report import write_report


def test_report_counts_per_province_and_total(tmp_path):
    results = [
        {"province": "Central", "status": "ok", "place_id": "CEN-01", "url": "https://a", "error": ""},
        {"province": "Central", "status": "failed", "place_id": "CEN-02", "url": "https://b", "error": "HTTP 500"},
        {"province": "General", "status": "ok", "place_id": "GEN-X", "url": "https://c.pdf", "error": ""},
    ]
    docs = [
        {"province": "Central", "format": "html", "sections": [{"text": "one two three four"}]},
        {"province": "General", "format": "pdf", "sections": [{"text": "a b"}, {"text": "c d"}]},
    ]
    chunks = [
        {"province": "Central", "place_id": "CEN-01", "text": "one two three four"},
        {"province": "Central", "place_id": "CEN-01", "text": "three four"},
        {"province": "General", "place_id": "GEN-X", "text": "a b c d"},
    ]
    path = tmp_path / "report.csv"
    rows = write_report(results, docs, chunks, path)
    by_prov = {r["province"]: r for r in rows}
    assert by_prov["Central"]["failed"] == 1
    assert "CEN-02 https://b (HTTP 500)" in by_prov["Central"]["failed_urls"]
    assert by_prov["Central"]["places"] == 1
    assert by_prov["Central"]["avg_chunk_words"] == 3
    assert by_prov["General"]["pdf_pages"] == 2
    assert by_prov["TOTAL"]["chunks"] == 3
    assert by_prov["TOTAL"]["links"] == 3
    with path.open(encoding="utf-8") as fh:
        assert len(list(csv.DictReader(fh))) == 3
