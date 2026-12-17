"""The evaluation set meets the brief (R7) and tool tasks are scored correctly."""

import collections
import csv
from pathlib import Path

from eval.tool_eval import check_tool_task, percentile

QUESTIONS = Path(__file__).resolve().parents[1] / "eval" / "questions.csv"


def _rows():
    with QUESTIONS.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def test_question_set_meets_the_brief_minimums():
    rows = _rows()
    counts = collections.Counter(r["type"] for r in rows)
    assert len(rows) >= 30
    assert counts["normal"] >= 10
    for kind in ("multi_hop", "unanswerable", "tool_task", "follow_up"):
        assert counts[kind] >= 5, kind
    assert len({r["qid"] for r in rows}) == len(rows)


def test_question_rows_are_consistent():
    for r in _rows():
        has_source = bool(r["expected_place_ids"] or r["expected_source_urls"])
        if r["type"] == "unanswerable":
            assert not has_source, r["qid"]
        elif r["type"] == "tool_task":
            assert r["expected_tool"] and r["expected_place_ids"], r["qid"]
        else:
            assert has_source, r["qid"]
        if r["type"] == "follow_up":
            assert "Follow-up to Q" in r["notes"], r["qid"]


def _route(*ids):
    return {"route": {"stops": [{"place_id": i} for i in ids], "distance_km": 90, "method": "osrm"},
            "tool_calls": [{"name": "plan_route"}]}


def test_route_task_passes_only_with_every_expected_stop():
    q = {"expected_tool": "plan_route", "expected_place_ids": "CEN-01|CEN-05|CEN-06"}
    assert check_tool_task(q, _route("CEN-01", "CEN-06", "CEN-05"))[0]
    passed, reason = check_tool_task(q, _route("CEN-01", "CEN-05"))
    assert not passed and "CEN-06" in reason
    assert not check_tool_task(q, {"tool_calls": [], "route": None})[0]


def test_ask_starting_point_task():
    q = {"expected_tool": "ask_starting_point", "expected_place_ids": "UVA-01"}
    assert check_tool_task(q, {"tool_calls": [{"name": "ask_starting_point"}], "route": None})[0]
    assert not check_tool_task(q, {"tool_calls": [{"name": "ask_starting_point"}],
                                   "route": {"stops": []}})[0]


def test_percentile():
    assert percentile([100, 200, 300, 400], 50) == 200
    assert percentile(list(range(1, 101)), 95) == 95
