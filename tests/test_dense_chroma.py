"""ChromaDB vector store for dense search (runs the real database, with a tiny
fake embedding model so no model download is needed)."""

import numpy as np
import pytest

pytest.importorskip("chromadb")

from app.search.dense import DenseSearch

WORDS = ["fort", "beach", "temple", "rock", "whale", "tea"]


class FakeModel:
    """Bag-of-words vectors over a small vocabulary, normalised."""

    def encode(self, texts, **kwargs):
        single = isinstance(texts, str)
        rows = []
        for text in [texts] if single else texts:
            v = np.array([text.lower().count(w) for w in WORDS], dtype=np.float32) + 0.01
            rows.append(v / np.linalg.norm(v))
        out = np.vstack(rows)
        return out[0] if single else out


def _chunk(cid, province, text):
    return {
        "chunk_id": cid, "place_id": cid[:6], "place_name": cid, "province": province,
        "source_type": "wikipedia", "source_url": "https://en.wikipedia.org/wiki/X",
        "title": cid, "section": "Intro", "format": "html",
        "date_downloaded": "2026-12-17", "text": text,
    }


CHUNKS = [
    _chunk("NTH-01-wikipedia-001", "Northern", "Jaffna fort built by the Portuguese, a fort"),
    _chunk("STH-01-wikipedia-001", "Southern", "Galle fort on the coast, fort walls and beach"),
    _chunk("STH-03-wikipedia-001", "Southern", "Mirissa beach whale watching whale tours"),
    _chunk("CEN-05-wikipedia-001", "Central", "Sigiriya rock fortress, a huge rock"),
]


@pytest.fixture()
def store(tmp_path):
    engine = DenseSearch(model=FakeModel())
    engine.build(CHUNKS)
    engine.save(index_path=tmp_path / "chroma", metadata_path=tmp_path / "meta.json")
    return tmp_path


def test_saved_in_chromadb_and_searchable_after_loading(store):
    engine = DenseSearch(model=FakeModel())
    engine.load(index_path=store / "chroma", metadata_path=store / "meta.json")
    assert engine.collection.count() == len(CHUNKS)
    hits = engine.search("whale watching", k=2)
    assert hits[0]["chunk_id"] == "STH-03-wikipedia-001"
    assert hits[0]["rank"] == 1 and 0 < hits[0]["score"] <= 1.0
    assert hits[0]["text"].startswith("Mirissa")


def test_province_filter_runs_inside_the_vector_database(store):
    engine = DenseSearch(model=FakeModel())
    engine.load(index_path=store / "chroma", metadata_path=store / "meta.json")
    northern = engine.search("historic fort", k=3, province="northern")
    assert [h["chunk_id"] for h in northern] == ["NTH-01-wikipedia-001"]
    southern = engine.search("historic fort", k=3, province="Southern")
    assert {h["province"] for h in southern} == {"Southern"}
    assert engine.search("fort", k=3, province="Atlantis") == []


def test_rebuild_replaces_the_old_vectors(store):
    engine = DenseSearch(model=FakeModel())
    engine.build(CHUNKS[:2])
    engine.save(index_path=store / "chroma", metadata_path=store / "meta.json")
    again = DenseSearch(model=FakeModel())
    again.load(index_path=store / "chroma", metadata_path=store / "meta.json")
    assert again.collection.count() == 2


def test_old_faiss_metadata_asks_for_a_rebuild(tmp_path):
    meta = tmp_path / "meta.json"
    meta.write_text('{"model_name": "all-MiniLM-L6-v2", "chunks": []}', encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="build_index"):
        DenseSearch(model=FakeModel()).load(index_path=tmp_path / "chroma", metadata_path=meta)
