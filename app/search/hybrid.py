
"""Hybrid keyword and semantic search for Island Trails."""

from __future__ import annotations

RRF_K = 60

CANDIDATE_K = 20


def reciprocal_rank_fusion(
    ranked_lists: list[list[dict]],
    rrf_k: int = RRF_K,
) -> list[dict]:
    """Combine multiple ranked search results using RRF."""

    if rrf_k <= 0:
        raise ValueError("RRF constant must be positive.")

    scores: dict[str, float] = {}

    documents: dict[str, dict] = {}

    for ranked_list in ranked_lists:
        seen: set[str] = set()

        for rank, hit in enumerate(ranked_list, start=1):
            chunk_id = hit["chunk_id"]

            if chunk_id in seen:
                continue

            seen.add(chunk_id)

            documents[chunk_id] = hit.copy()

            scores[chunk_id] = (
                scores.get(chunk_id, 0.0)
                + 1.0 / (rrf_k + rank)
            )

    ranked_ids = sorted(
        scores,
        key=lambda chunk_id: (-scores[chunk_id], chunk_id),
    )

    results = []

    for rank, chunk_id in enumerate(ranked_ids, start=1):
        hit = documents[chunk_id].copy()

        hit["score"] = float(scores[chunk_id])

        hit["rank"] = rank

        results.append(hit)

    return results
