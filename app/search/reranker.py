"""Cross-encoder reranking for Island Trails."""

from __future__ import annotations

from sentence_transformers import CrossEncoder

RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class CrossEncoderReranker:
    """Rerank retrieved document chunks."""

    def __init__(
        self,
        model_name: str = RERANKER_MODEL,
    ) -> None:
        self.model_name = model_name

        self.model = CrossEncoder(
            model_name,
            device="cpu",
            max_length=512,
        )

    def rerank(
        self,
        query: str,
        hits: list[dict],
        k: int = 5,
    ) -> list[dict]:
        """Return the top k reranked search hits."""

        if not query.strip() or not hits or k <= 0:
            return []

        pairs = [
            (query, hit["text"])
            for hit in hits
        ]

        scores = self.model.predict(
            pairs,
            batch_size=8,
            show_progress_bar=False,
        )

        ranked_indices = sorted(
            range(len(hits)),
            key=lambda i: float(scores[i]),
            reverse=True,
        )

        results = []

        for rank, index in enumerate(
            ranked_indices[:k],
            start=1,
        ):
            hit = hits[index].copy()

            hit["score"] = float(scores[index])

            hit["rank"] = rank

            results.append(hit)

        return results
