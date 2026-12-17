"""Tool-task evaluation: does the assistant pick the right tool and the right places?

    python -m eval.tool_eval            # needs the API running (API_URL, default port 8010)

For every `tool_task` row in eval/questions.csv it asks the API and checks:
- the expected tool (expected_tool column) appears in the answer's tool calls;
- for a route, every expected place is a stop on the route.
It prints the task success rate and the response time (median and 95th percentile)
and saves eval/results/tool_eval_<date>.csv.
"""

from __future__ import annotations

import csv
import math
import os
import statistics
import time
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS_FILE = ROOT / "eval" / "questions.csv"
RESULTS_DIR = ROOT / "eval" / "results"


def api_url() -> str:
    url = os.getenv("API_URL", "").strip()
    if not url:
        env = ROOT / ".env"
        if env.exists():
            for line in env.read_text(encoding="utf-8").splitlines():
                if line.startswith("API_URL="):
                    url = line.split("=", 1)[1].strip()
    return (url or "http://127.0.0.1:8010").rstrip("/")


def check_tool_task(question: dict, response: dict) -> tuple[bool, str]:
    """(passed, reason) for one tool task."""
    expected_tool = question.get("expected_tool", "").strip()
    tools = [t.get("name") for t in response.get("tool_calls", [])]
    if expected_tool not in tools:
        return False, f"expected {expected_tool}, got {tools or 'no tools'}"
    expected_ids = [p for p in question.get("expected_place_ids", "").split("|") if p]
    if expected_tool == "plan_route":
        route = response.get("route") or {}
        stops = [s.get("place_id") for s in route.get("stops", [])]
        missing = [p for p in expected_ids if p not in stops]
        if missing:
            return False, f"route is missing {missing} (stops: {stops})"
        return True, f"{len(stops)} stops, {route.get('distance_km')} km ({route.get('method')})"
    if expected_tool == "ask_starting_point":
        if response.get("route"):
            return False, "planned a route without asking where the traveller starts"
        return True, "asked for the starting point"
    return True, "tool used"


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile."""
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return ordered[rank - 1]


def main() -> None:
    with QUESTIONS_FILE.open(encoding="utf-8-sig", newline="") as fh:
        tasks = [q for q in csv.DictReader(fh) if q.get("type") == "tool_task"]
    url = api_url()
    print(f"Tool tasks: {len(tasks)} | API: {url}\n")

    rows, latencies = [], []
    for q in tasks:
        started = time.perf_counter()
        try:
            resp = requests.post(f"{url}/ask", json={"question": q["question"]}, timeout=60)
            resp.raise_for_status()
            body = resp.json()
            passed, reason = check_tool_task(q, body)
        except requests.RequestException as exc:
            passed, reason = False, f"API error: {exc}"
        ms = round((time.perf_counter() - started) * 1000)
        latencies.append(ms)
        print(f"{q['qid']}: {'PASS' if passed else 'FAIL'} ({ms} ms) {reason}")
        rows.append({"qid": q["qid"], "question": q["question"],
                     "expected_tool": q.get("expected_tool", ""), "passed": int(passed),
                     "reason": reason, "latency_ms": ms})

    if not rows:
        print("No tool tasks found.")
        return
    success = sum(r["passed"] for r in rows) / len(rows)
    print("\n========== TOOL TASK SUMMARY ==========")
    print(f"Task success: {success:.0%} ({sum(r['passed'] for r in rows)}/{len(rows)})")
    print(f"Response time: median {statistics.median(latencies):.0f} ms, "
          f"95th percentile {percentile(latencies, 95):.0f} ms")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"tool_eval_{date.today().isoformat()}.csv"
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nResults saved to: {out}")


if __name__ == "__main__":
    main()
