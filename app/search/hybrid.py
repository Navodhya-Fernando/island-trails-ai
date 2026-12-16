"""Hybrid keyword and semantic search for Island Trails."""

from __future__ import annotations

from functools import lru_cache

from app.search.bm25 import BM25Search
from app.search.dense import DenseSearch
from app.search.reranker import CrossEncoderReranker
from app.telemetry import hits_event, stage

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
        key=lambda chunk_id: (
            -scores[chunk_id],
            chunk_id,
        ),
    )

    results = []

    for rank, chunk_id in enumerate(ranked_ids, start=1):
        hit = documents[chunk_id].copy()

        hit["score"] = float(scores[chunk_id])
        hit["rank"] = rank

        results.append(hit)

    return results


class HybridSearch:
    """Combine BM25, dense retrieval, RRF and reranking."""

    def __init__(self) -> None:
        self.dense = DenseSearch()
        self.dense.load()

        self.bm25 = BM25Search.load()

        if self.bm25.chunks != self.dense.chunks:
            raise ValueError(
                "BM25 and dense indexes do not match. "
                "Rebuild both indexes."
            )

        self.reranker = CrossEncoderReranker()

    def search(
        self,
        query: str,
        k: int = 5,
        province: str | None = None,
    ) -> list[dict]:
        """Retrieve and rerank relevant document chunks."""

        query = query.strip()

        if not query or k <= 0:
            return []

        if province is not None:
            province = province.strip() or None

        with stage("bm25"):
            bm25_hits = self.bm25.search(
                query=query,
                k=CANDIDATE_K,
                province=province,
            )
        hits_event("bm25_hits", bm25_hits)

        with stage("dense"):
            dense_hits = self.dense.search(
                query=query,
                k=CANDIDATE_K,
                province=province,
            )
        hits_event("dense_hits", dense_hits)

        with stage("fusion"):
            fused_hits = reciprocal_rank_fusion(
                [bm25_hits, dense_hits],
                rrf_k=RRF_K,
            )
        hits_event("fusion_hits", fused_hits)

        if not fused_hits:
            return []

        with stage("rerank"):
            results = self.reranker.rerank(
                query=query,
                hits=fused_hits,
                k=k,
            )
        hits_event("rerank_hits", results)

        return results


@lru_cache(maxsize=1)
def get_search_engine() -> HybridSearch:
    """Load and reuse a single search engine."""

    return HybridSearch()


def search(
    query: str,
    k: int = 5,
    province: str | None = None,
) -> list[dict]:
    """Public search function used by the project."""

    if not query.strip() or k <= 0:
        return []

    engine = get_search_engine()

    return engine.search(
        query=query,
        k=k,
        province=province,
    )


if __name__ == "__main__":
    question = "Where can I visit an ancient rock fortress?"

    hits = search(question, k=5)

    print(f"Question: {question}")

    for hit in hits:
        print("-" * 60)
        print(f"Rank: {hit['rank']}")
        print(f"Place: {hit['place_name']}")
        print(f"Province: {hit['province']}")
        print(f"Score: {hit['score']:.4f}")
        print(f"Chunk ID: {hit['chunk_id']}")
        print(f"Source: {hit['source_url']}")
        print(f"Text: {hit['text'][:200]}")