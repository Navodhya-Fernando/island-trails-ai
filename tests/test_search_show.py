"""app.search.show prints each step of hybrid search (Checkpoint 1 demo item 2)."""
from app.search.show import compare, render


def _hit(cid, place, rank, score=1.0):
    return {"chunk_id": cid, "place_id": cid[:6], "place_name": place, "province": "Southern",
            "source_type": "wikipedia", "section": "Wildlife", "text": f"{place} text", "score": score, "rank": rank}


class _List:
    def __init__(self, hits):
        self.hits = hits
        self.calls = []

    def search(self, query, k, province):
        self.calls.append((query, k, province))
        return self.hits


class _Reranker:
    def rerank(self, query, hits, k):
        return [dict(h, rank=i) for i, h in enumerate(hits[:k], start=1)]


class _Engine:
    def __init__(self):
        self.bm25 = _List([_hit("STH-06-a", "Mirissa", 1), _hit("STH-01-a", "Galle Fort", 2)])
        self.dense = _List([_hit("STH-06-a", "Mirissa", 1, .8), _hit("STH-03-a", "Unawatuna", 2, .6)])
        self.reranker = _Reranker()


def test_compare_runs_every_step_with_the_region_filter():
    engine = _Engine()
    result = compare(engine, "whales in Mirissa", "Southern")
    assert engine.bm25.calls == [("whales in Mirissa", 20, "Southern")]
    assert engine.dense.calls == [("whales in Mirissa", 20, "Southern")]
    assert result["fused"][0]["chunk_id"] == "STH-06-a"   # found by both, ranked first
    assert len(result["fused"]) == 3 and len(result["reranked"]) == 3


def test_render_shows_both_searches_and_where_each_combined_hit_came_from():
    text = render("whales in Mirissa", "Southern", compare(_Engine(), "whales in Mirissa", "Southern"))
    assert "1. Keyword search (BM25)" in text and "2. Vector search (ChromaDB)" in text
    assert "[keyword #1, vector #1]" in text           # the chunk both searches found
    assert "[vector #2]" in text and "[keyword #2]" in text
    assert "(1 chunks were found by both)" in text
    assert "Mirissa · Wildlife (wikipedia)" in text
