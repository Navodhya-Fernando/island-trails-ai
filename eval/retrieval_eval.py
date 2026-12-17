
"""
Retrieval evaluation for Island Trails AI.

Calculates Recall@5 and Mean Reciprocal Rank (MRR)
using the project's existing search function.
"""

import csv
from datetime import date
from pathlib import Path

from app.search.hybrid import search

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
QUESTIONS_FILE = PROJECT_ROOT / "eval" / "questions.csv"
RESULTS_DIR = PROJECT_ROOT / "eval" / "results"

# Evaluation settings
TOP_K = 5


def load_questions():
    """Load evaluation questions from the CSV file."""
    with QUESTIONS_FILE.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        return list(csv.DictReader(file))


def evaluate_question(question):
    """Evaluate one question using the existing search function."""

    # Tool tasks test the tools (eval/tool_eval.py), not document retrieval.
    if question.get("type") == "tool_task":
        return None, None

    query = question["question"]

    results = search(
        query,
        k=TOP_K,
        province=question["province"].strip() or None,
    )

    # Expected relevant place IDs
    expected_ids = {
        place_id.strip()
        for place_id in question.get("expected_place_ids", "").split("|")
        if place_id.strip()
    }

    # Expected relevant source URLs
    expected_urls = {
        url.strip()
        for url in question.get("expected_source_urls", "").split("|")
        if url.strip()
    }

    # Find ranks of relevant search results
    relevant_ranks = []

    for position, hit in enumerate(results, start=1):
        place_match = (
            hit.get("place_id") in expected_ids
            if expected_ids else False
        )

        source_match = (
            hit.get("source_url") in expected_urls
            if expected_urls else False
        )

        if place_match or source_match:
            relevant_ranks.append(hit.get("rank", position))

    # Unanswerable questions have no expected retrieval source.
    if not expected_ids and not expected_urls:
        return None, None

    # Recall@5: whether a relevant source appears in the top 5
    recall_at_5 = 1 if relevant_ranks else 0

    # MRR: reciprocal rank of the first relevant result
    reciprocal_rank = (
        1 / min(relevant_ranks)
        if relevant_ranks else 0
    )

    return recall_at_5, reciprocal_rank


def run_evaluation():
    """Run evaluation for all questions and save the results."""

    questions = load_questions()

    print(f"Loaded {len(questions)} questions.")
    print(f"Evaluating the top {TOP_K} search results...\n")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    evaluation_results = []
    recall_values = []
    reciprocal_rank_values = []

    for question in questions:

        recall, mrr = evaluate_question(question)

        if recall is not None:
            recall_values.append(recall)
            reciprocal_rank_values.append(mrr)

        result_row = {
            "qid": question["qid"],
            "province": question["province"],
            "type": question["type"],
            "recall_at_5": (
                recall if recall is not None else "N/A"
            ),
            "reciprocal_rank": (
                round(mrr, 4) if mrr is not None else "N/A"
            )
        }

        evaluation_results.append(result_row)

        print(
            f"{question['qid']}: "
            f"Recall@5={result_row['recall_at_5']}, "
            f"MRR={result_row['reciprocal_rank']}"
        )

    # Calculate average metrics over answerable questions
    if recall_values:
        average_recall = sum(recall_values) / len(recall_values)
        average_mrr = (
            sum(reciprocal_rank_values)
            / len(reciprocal_rank_values)
        )
    else:
        average_recall = 0
        average_mrr = 0

    # Save per-question results
    output_file = (
        RESULTS_DIR
        / f"retrieval_{date.today().isoformat()}.csv"
    )

    fieldnames = [
        "qid",
        "province",
        "type",
        "recall_at_5",
        "reciprocal_rank"
    ]

    with output_file.open(
        "w", encoding="utf-8", newline=""
    ) as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(evaluation_results)

    # Print summary
    print("\n========== EVALUATION SUMMARY ==========")
    print(f"Total questions: {len(questions)}")
    types = [q.get("type", "") for q in questions]
    print(f"Scored for retrieval: {len(recall_values)}")
    print(f"Not scored: {types.count('unanswerable')} cannot-answer, "
          f"{types.count('tool_task')} tool tasks (see eval/tool_eval.py)")
    print(f"Recall@5: {average_recall:.4f}")
    print(f"MRR: {average_mrr:.4f}")
    print(f"\nResults saved to: {output_file}")


if __name__ == "__main__":
    run_evaluation()
