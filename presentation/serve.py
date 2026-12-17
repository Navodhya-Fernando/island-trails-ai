"""Serve the Checkpoint 1 deck on 127.0.0.1 only, with the latest evaluation results.

    python presentation/serve.py            # http://127.0.0.1:8090
    python presentation/serve.py --port 8091

Serves the files in presentation/ and one extra address, /api/results, which reads
eval/questions.csv and the newest eval/results/retrieval_<date>.csv and
tool_eval_<date>.csv. Nothing else in the repo (such as .env) is reachable.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EVAL = ROOT / "eval"
RESULTS = EVAL / "results"
TYPES = ["normal", "multi_hop", "follow_up", "unanswerable", "tool_task"]


def _latest(pattern: str) -> Path | None:
    """Newest file in eval/results whose name is <prefix>YYYY-MM-DD.csv."""
    rx = re.compile(pattern)
    files = sorted(p for p in RESULTS.glob("*.csv") if rx.fullmatch(p.name))
    return files[-1] if files else None


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _date(path: Path) -> str:
    return re.search(r"\d{4}-\d{2}-\d{2}", path.name).group(0)


def results() -> dict:
    out: dict = {}
    questions = EVAL / "questions.csv"
    if questions.exists():
        rows = _rows(questions)
        out["total"] = len(rows)
        out["types"] = {t: sum(r["type"] == t for r in rows) for t in TYPES}

    path = _latest(r"retrieval_\d{4}-\d{2}-\d{2}\.csv")
    if path:
        scored = [r for r in _rows(path) if r["recall_at_5"] not in ("", "N/A")]
        if scored:
            out["retrieval"] = {
                "date": _date(path),
                "scored": len(scored),
                "recall": sum(float(r["recall_at_5"]) for r in scored) / len(scored),
                "mrr": sum(float(r["reciprocal_rank"]) for r in scored) / len(scored),
                "not_first": [r["qid"] for r in scored if float(r["reciprocal_rank"]) < 1],
            }

    path = _latest(r"tool_eval_\d{4}-\d{2}-\d{2}\.csv")
    if path:
        rows = _rows(path)
        times = sorted(float(r["latency_ms"]) for r in rows)
        out["tools"] = {
            "date": _date(path),
            "passed": sum(r["passed"] == "1" for r in rows),
            "total": len(rows),
            "median_ms": statistics.median(times) if times else None,
            "p95_ms": times[max(0, math.ceil(0.95 * len(times)) - 1)] if times else None,
        }
    return out


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 (http.server naming)
        if self.path.split("?")[0] == "/api/results":
            body = json.dumps(results()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8090)
    port = parser.parse_args().port
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(HERE)))
    print(f"Deck: http://127.0.0.1:{port}  (results from {RESULTS.relative_to(ROOT)})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
