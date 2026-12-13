"""Smoke tests for the Island Trails search engine."""

from __future__ import annotations

from time import perf_counter

from app.schemas import SearchHit
from app.search.hybrid import (
    get_search_engine,
    reciprocal_rank_fusion,
    search,
)


def test_rrf() -> None:
    """Verify Reciprocal Rank Fusion."""

    bm25_hits = [
        {"chunk_id": "A"},
        {"chunk_id": "B"},
        {"chunk_id": "C"},
    ]

    dense_hits = [
        {"chunk_id": "B"},
        {"chunk_id": "C"},
        {"chunk_id": "A"},
    ]

    hits = reciprocal_rank_fusion(
        [bm25_hits, dense_hits]
    )

    assert len(hits) == 3
    assert hits[0]["chunk_id"] == "B"

    assert reciprocal_rank_fusion([]) == []

    assert len(
        reciprocal_rank_fusion(
            [[{"chunk_id": "A"}, {"chunk_id": "A"}]]
        )
    ) == 1

    print("RRF tests passed.")


def run_tests() -> None:
    """Verify hybrid search and measure response times."""

    test_rrf()

    print("\nLoading search engine...")

    start = perf_counter()

    engine = get_search_engine()

    load_time = perf_counter() - start

    print(
        f"Engine loading time: "
        f"{load_time:.3f} seconds"
    )

    print(
        f"Indexed chunks: "
        f"{len(engine.dense.chunks)}"
    )

    assert engine is get_search_engine()

    print("Model caching passed.")

    questions = [
        "Tell me about Sigiriya.",
        "Where can I see a sacred Buddhist relic?",
        "Where can I visit an ancient rock fortress?",
        "What can I visit in Central Province?",
        "Tell me about tourist attractions in Sri Lanka.",
    ]

    timings = []

    for question in questions:
        start = perf_counter()

        hits = search(question, k=5)

        elapsed = perf_counter() - start

        timings.append(elapsed)

        assert len(hits) == 5

        validated = [
            SearchHit.model_validate(hit)
            for hit in hits
        ]

        ids = [
            hit.chunk_id
            for hit in validated
        ]

        assert len(ids) == len(set(ids))

        assert [
            hit.rank
            for hit in validated
        ] == list(range(1, 6))

        assert all(
            validated[i].score >= validated[i + 1].score
            for i in range(len(validated) - 1)
        )

        print("\n" + "=" * 60)

        print(f"Question: {question}")
        print(f"Hits: {len(hits)}")
        print(f"Time: {elapsed:.3f} seconds")

        for hit in hits:
            print(
                f"{hit['rank']}. "
                f"{hit['place_name']} | "
                f"{hit['province']} | "
                f"{hit['score']:.4f}"
            )

    central_hits = search(
        "Tourist attractions",
        province="Central",
    )

    assert central_hits

    assert all(
        hit["province"] == "Central"
        for hit in central_hits
    )

    print("\nCentral province filtering passed.")

    lowercase_hits = search(
        "Tourist attractions",
        province="central",
    )

    assert lowercase_hits

    assert all(
        hit["province"] == "Central"
        for hit in lowercase_hits
    )

    print("Case-insensitive filtering passed.")

    assert search(
        "Tourist attractions",
        province="Invalid Province",
    ) == []

    print("Invalid province test passed.")

    assert search("") == []
    assert search("   ") == []
    assert search("Sigiriya", k=0) == []
    assert search("Sigiriya", k=-1) == []

    print("Empty and invalid input tests passed.")

    assert len(search("Sigiriya", k=1)) == 1
    assert len(search("Sigiriya", k=3)) == 3

    print("Custom k values passed.")

    average_time = sum(timings) / len(timings)
    maximum_time = max(timings)

    print("\n" + "=" * 60)

    print("All functional smoke tests passed.")

    print(
        f"Average warm search time: "
        f"{average_time:.3f} seconds"
    )

    print(
        f"Maximum warm search time: "
        f"{maximum_time:.3f} seconds"
    )

    if average_time <= 2:
        print("Average latency target met.")
    else:
        print(
            "Average latency target not met. "
            "Further tuning required."
        )

    if maximum_time <= 2:
        print("All measured searches completed within 2 seconds.")
    else:
        print("Some measured searches exceeded 2 seconds.")


if __name__ == "__main__":
    run_tests()