
"""Compare BM25, Hybrid, and Hybrid + Reranker retrieval."""

import csv
from datetime import date
from pathlib import Path

from app.search.hybrid import (
    CANDIDATE_K,
    get_search_engine,
    reciprocal_rank_fusion,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
QUESTIONS_FILE = PROJECT_ROOT / "eval" / "questions.csv"
RESULTS_DIR = PROJECT_ROOT / "eval" / "results"

TOP_K = 5


def load_questions():
    """Load evaluation questions from the CSV file."""

    with QUESTIONS_FILE.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        return list(csv.DictReader(file))


def calculate_metrics(results, question):
    """Calculate Recall@5 and MRR for one question."""

    # Tool tasks test the tools (eval/tool_eval.py), not document retrieval.
    if question.get("type") == "tool_task":
        return None, None

    expected_ids = {
        item.strip()
        for item in question["expected_place_ids"].split("|")
        if item.strip()
    }

    expected_urls = {
        item.strip()
        for item in question["expected_source_urls"].split("|")
        if item.strip()
    }

    if not expected_ids and not expected_urls:
        return None, None

    matched_ids = set()
    relevant_ranks = []

    for position, hit in enumerate(results, start=1):
        place_id = hit.get("place_id")
        source_url = hit.get("source_url")

        if expected_ids:
            if place_id in expected_ids:
                matched_ids.add(place_id)
                relevant_ranks.append(
                    hit.get("rank", position)
                )
        elif source_url in expected_urls:
            relevant_ranks.append(
                hit.get("rank", position)
            )

    # Recall measures the proportion of expected places retrieved.
    if expected_ids:
        recall_at_5 = len(matched_ids) / len(expected_ids)
    else:
        recall_at_5 = 1 if relevant_ranks else 0

    # MRR measures the rank of the first relevant result.
    reciprocal_rank = (
        1 / min(relevant_ranks)
        if relevant_ranks else 0
    )

    return recall_at_5, reciprocal_rank


def retrieve_results(engine, question):
    """Run the three retrieval configurations."""

    query = question["question"]
    province = question["province"].strip() or None

    # Method 1: BM25 only
    bm25_hits = engine.bm25.search(
        query=query,
        k=TOP_K,
        province=province,
    )

    # Retrieve candidates for hybrid search
    bm25_candidates = engine.bm25.search(
        query=query,
        k=CANDIDATE_K,
        province=province,
    )

    dense_candidates = engine.dense.search(
        query=query,
        k=CANDIDATE_K,
        province=province,
    )

    # Method 2: Hybrid without reranker
    fused_hits = reciprocal_rank_fusion(
        [bm25_candidates, dense_candidates]
    )

    hybrid_hits = fused_hits[:TOP_K]

    # Method 3: Hybrid with reranker
    reranked_hits = engine.reranker.rerank(
        query=query,
        hits=fused_hits,
        k=TOP_K,
    )

    return {
        "bm25": bm25_hits,
        "hybrid": hybrid_hits,
        "reranker": reranked_hits,
    }


def print_q23_diagnostics(retrieved):
    """Print the retrieved places for Q23."""

    print("\n========== Q23 RETRIEVAL DIAGNOSTICS ==========")

    for method, hits in retrieved.items():
        print(f"\n{method.upper()} RESULTS:")

        for position, hit in enumerate(hits, start=1):
            print(
                f"Position: {position} | "
                f"Place ID: {hit.get('place_id')} | "
                f"Place: {hit.get('place_name')} | "
                f"Rank: {hit.get('rank')}"
            )


def run_comparison():
    """Evaluate and compare all three retrieval methods."""

    questions = load_questions()

    print(f"Loaded {len(questions)} questions.")
    print(f"Evaluating top {TOP_K} results for each method.\n")

    # Load existing search components and indexes.
    # No index rebuilding or backend file modification.
    engine = get_search_engine()

    methods = ["bm25", "hybrid", "reranker"]

    all_results = []
    method_metrics = {
        method: {"recall": [], "mrr": []}
        for method in methods
    }

    for question in questions:
        retrieved = retrieve_results(engine, question)

        # Extra diagnostic output for the Q23 multi-hop question.
        if question["qid"] == "Q23":
            print_q23_diagnostics(retrieved)

        row = {
            "qid": question["qid"],
            "province": question["province"],
            "type": question["type"],
        }

        for method in methods:
            recall, mrr = calculate_metrics(
                retrieved[method],
                question,
            )

            row[f"{method}_recall_at_5"] = (
                round(recall, 4)
                if recall is not None else "N/A"
            )

            row[f"{method}_mrr"] = (
                round(mrr, 4)
                if mrr is not None else "N/A"
            )

            if recall is not None:
                method_metrics[method]["recall"].append(recall)
                method_metrics[method]["mrr"].append(mrr)

        all_results.append(row)

        print(
            f"{question['qid']}: "
            f"BM25 Recall@5={row['bm25_recall_at_5']}, "
            f"MRR={row['bm25_mrr']} | "
            f"Hybrid Recall@5={row['hybrid_recall_at_5']}, "
            f"MRR={row['hybrid_mrr']} | "
            f"Reranker Recall@5={row['reranker_recall_at_5']}, "
            f"MRR={row['reranker_mrr']}"
        )

    # Calculate average metrics
    print("\n========== COMPARISON SUMMARY ==========")

    for method in methods:
        recalls = method_metrics[method]["recall"]
        mrrs = method_metrics[method]["mrr"]

        average_recall = (
            sum(recalls) / len(recalls) if recalls else 0
        )

        average_mrr = (
            sum(mrrs) / len(mrrs) if mrrs else 0
        )

        print(f"\n{method.upper()}")
        print(f"Recall@5: {average_recall:.4f}")
        print(f"MRR:      {average_mrr:.4f}")

    # Save per-question comparison results
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    output_file = (
        RESULTS_DIR
        / f"retrieval_comparison_{date.today().isoformat()}.csv"
    )

    fieldnames = [
        "qid",
        "province",
        "type",
        "bm25_recall_at_5",
        "bm25_mrr",
        "hybrid_recall_at_5",
        "hybrid_mrr",
        "reranker_recall_at_5",
        "reranker_mrr",
    ]

    with output_file.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_results)

    print(f"\nComparison results saved to: {output_file}")

    # Identify up to three genuinely underperforming questions.
    answerable_rows = [
        row for row in all_results
        if row["bm25_mrr"] != "N/A"
    ]

    scored_rows = []

    for row in answerable_rows:
        average_mrr = sum(
            row[f"{method}_mrr"]
            for method in methods
        ) / len(methods)

        if average_mrr < 1.0:
            scored_rows.append((average_mrr, row))

    worst_questions = sorted(
        scored_rows,
        key=lambda item: item[0],
    )[:3]

    print("\n========== WORST-PERFORMING QUESTIONS ==========")

    if not worst_questions:
        print("No questions with imperfect average MRR.")
    else:
        for average_mrr, row in worst_questions:
            print(
                f"{row['qid']}: "
                f"Average MRR={average_mrr:.4f}"
            )


if __name__ == "__main__":
    run_comparison()
