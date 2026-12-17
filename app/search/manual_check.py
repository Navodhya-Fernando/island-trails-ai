"""Manual retrieval checks using the full dataset."""

from __future__ import annotations

from time import perf_counter

from app.schemas import SearchHit
from app.search.bm25 import FULL_PATH, load_chunks
from app.search.hybrid import get_search_engine, search


def main() -> None:
    """Check five questions against the real dataset."""

    full_chunks = load_chunks(FULL_PATH)

    print("Loading the search engine...")

    start = perf_counter()

    engine = get_search_engine()

    loading_time = perf_counter() - start

    assert engine.dense.chunks == full_chunks

    print(f"Indexed chunks: {len(full_chunks)}")
    print(f"Engine loading time: {loading_time:.3f} seconds")

    questions = [
        {
            "question": "Tell me about Sigiriya.",
            "province": None,
            "expected": "CEN-05",
        },
        {
            "question": "Where can I see the sacred tooth relic of Buddha?",
            "province": None,
            "expected": "CEN-01",
        },
        {
            "question": "Tell me about Horton Plains and World's End.",
            "province": "Central",
            "expected": "CEN-04",
        },
        {
            "question": "Where can I climb the Ambuluwawa spiral tower?",
            "province": "Central",
            "expected": "CEN-07",
        },
        {
            "question": "Tell me about Galle Fort.",
            "province": "Southern",
            "expected": "STH-01",
        },
    ]

    timings = []
    reciprocal_ranks = []
    successful_questions = 0

    for number, item in enumerate(questions, start=1):
        question = item["question"]
        province = item["province"]
        expected = item["expected"]

        start = perf_counter()

        hits = search(
            query=question,
            k=5,
            province=province,
        )

        elapsed = perf_counter() - start

        timings.append(elapsed)

        assert len(hits) == 5

        validated = [
            SearchHit.model_validate(hit)
            for hit in hits
        ]

        if province is not None:
            assert all(
                hit.province == province
                for hit in validated
            )

        matching_ranks = [
            hit.rank
            for hit in validated
            if hit.place_id == expected
        ]

        if matching_ranks:
            successful_questions += 1
            reciprocal_ranks.append(
                1.0 / min(matching_ranks)
            )
        else:
            reciprocal_ranks.append(0.0)

        print("\n" + "=" * 70)

        print(f"Question {number}: {question}")
        print(f"Province filter: {province}")
        print(f"Expected place ID: {expected}")
        print(f"Search time: {elapsed:.3f} seconds")

        for hit in hits:
            print("-" * 70)
            print(f"Rank: {hit['rank']}")
            print(f"Place ID: {hit['place_id']}")
            print(f"Place: {hit['place_name']}")
            print(f"Province: {hit['province']}")
            print(f"Score: {hit['score']:.4f}")
            print(f"Source: {hit['source_url']}")
            print(f"Section: {hit['section']}")
            print(f"Text: {hit['text'][:250]}")

        if matching_ranks:
            print("Expected place found in top 5: YES")
            print(f"First matching rank: {min(matching_ranks)}")
        else:
            print("Expected place found in top 5: NO")

    average_time = sum(timings) / len(timings)
    maximum_time = max(timings)
    minimum_time = min(timings)

    hit_rate = successful_questions / len(questions)

    mrr = sum(reciprocal_ranks) / len(questions)

    print("\n" + "=" * 70)

    print("FULL DATASET CHECK SUMMARY")

    print(f"Indexed chunks: {len(full_chunks)}")
    print(f"Questions tested: {len(questions)}")
    print(f"Successful questions: {successful_questions}")
    print(f"Hit Rate@5: {hit_rate:.4f}")
    print(f"MRR: {mrr:.4f}")
    print(f"Average search time: {average_time:.3f} seconds")
    print(f"Maximum search time: {maximum_time:.3f} seconds")
    print(f"Minimum search time: {minimum_time:.3f} seconds")

    if maximum_time <= 2:
        print("All measured searches met the latency target.")
    else:
        print("Some searches exceeded the latency target.")

    print("Full dataset manual checks completed.")


if __name__ == "__main__":
    main()