"""Show hybrid search step by step: keyword results, vector results, combined, reranked.

For the Checkpoint 1 demo ("show the top results from keyword search and from vector
search, combined"). It runs the same steps as HybridSearch.search, but prints each one.

    python -m app.search.show "Can I go whale watching in Mirissa?"
    python -m app.search.show "Which historic fort has Portuguese origins?" --region Northern
"""
from __future__ import annotations

import argparse
import textwrap

from app.search.hybrid import CANDIDATE_K, RRF_K, reciprocal_rank_fusion

PROVINCES = ["Central", "Eastern", "North Central", "North Western", "Northern",
             "Sabaragamuwa", "Southern", "Uva", "Western"]


def compare(engine, query: str, province: str | None = None, show: int = 5, k: int = 5) -> dict:
    """Run each step of hybrid search and return every ranked list."""
    bm25 = engine.bm25.search(query=query, k=CANDIDATE_K, province=province)
    dense = engine.dense.search(query=query, k=CANDIDATE_K, province=province)
    fused = reciprocal_rank_fusion([bm25, dense], rrf_k=RRF_K)
    reranked = engine.reranker.rerank(query=query, hits=fused, k=k) if fused else []
    return {"bm25": bm25, "dense": dense, "fused": fused, "reranked": reranked, "show": show}


def _label(hit: dict) -> str:
    return f"{hit['place_name']} · {hit['section']} ({hit['source_type']})"


def render(query: str, province: str | None, result: dict, width: int = 100) -> str:
    show = result["show"]
    bm25_rank = {h["chunk_id"]: h["rank"] for h in result["bm25"]}
    dense_rank = {h["chunk_id"]: h["rank"] for h in result["dense"]}
    lines = [f'Question: "{query}"', f"Region:   {province or 'All of Sri Lanka'}", ""]

    def block(title: str, hits: list[dict], extra) -> None:
        lines.append(title)
        if not hits:
            lines.append("  (no results)")
        for i, hit in enumerate(hits[:show], start=1):
            lines.append(f"  {i}. {_label(hit)}{extra(hit)}")
            lines.append(f"     {hit['chunk_id']}")
        lines.append("")

    block(f"1. Keyword search (BM25), top {show} of {len(result['bm25'])}", result["bm25"],
          lambda h: f"   score {h['score']:.2f}")
    block(f"2. Vector search (ChromaDB), top {show} of {len(result['dense'])}", result["dense"],
          lambda h: f"   similarity {h['score']:.2f}")

    def found_in(hit: dict) -> str:
        where = []
        if hit["chunk_id"] in bm25_rank:
            where.append(f"keyword #{bm25_rank[hit['chunk_id']]}")
        if hit["chunk_id"] in dense_rank:
            where.append(f"vector #{dense_rank[hit['chunk_id']]}")
        return "   [" + ", ".join(where) + "]"

    both = sum(1 for cid in bm25_rank if cid in dense_rank)
    block(f"3. Combined with reciprocal rank fusion (k = {RRF_K}), top {show} of {len(result['fused'])}"
          f" ({both} chunks were found by both)", result["fused"], found_in)
    block("4. Reranked by the cross-encoder: the top 3 go to the language model", result["reranked"], found_in)

    if result["reranked"]:
        best = result["reranked"][0]["text"].replace("\n", " ")
        lines.append("Best passage:")
        lines += textwrap.wrap(best[:400] + ("..." if len(best) > 400 else ""), width,
                               initial_indent="  ", subsequent_indent="  ")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Show each step of hybrid search for one question.")
    parser.add_argument("question")
    parser.add_argument("--region", choices=PROVINCES, help="filter to one province (default: all)")
    parser.add_argument("--show", type=int, default=5, help="results to print per step (default 5)")
    args = parser.parse_args()

    from app.search.hybrid import get_search_engine  # loads the models: a few seconds

    result = compare(get_search_engine(), args.question.strip(), args.region, show=args.show)
    print(render(args.question.strip(), args.region, result))


if __name__ == "__main__":
    main()
