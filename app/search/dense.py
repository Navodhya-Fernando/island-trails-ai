"""Dense semantic search: Sentence Transformers embeddings stored in ChromaDB.

ChromaDB is an open-source (Apache 2.0) vector database. It runs in-process with
its data saved under data/index/chroma, so there is no server, account or cost,
and everything stays on localhost. The province filter runs inside the database
as a metadata filter (`where={"province": ...}`).

The class keeps the interface of the earlier FAISS version (build, save, load,
search, .chunks), so hybrid search and the API did not change.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from app.schemas import Chunk
from app.search.bm25 import ROOT_DIR, SAMPLE_PATH, load_chunks

MODEL_NAME = "all-MiniLM-L6-v2"

INDEX_DIR = ROOT_DIR / "data" / "index"

CHROMA_PATH = INDEX_DIR / "chroma"

COLLECTION_NAME = "island_trails_chunks"

# kept for scripts that print where the dense index lives
INDEX_PATH = CHROMA_PATH

METADATA_PATH = INDEX_DIR / "dense_metadata.json"

ADD_BATCH = 500

# Fields copied into the vector database for filtering. Chroma metadata values
# must be str, int, float or bool, never None.
FILTER_FIELDS = ("chunk_id", "place_id", "place_name", "province", "source_type")


def _client(path: Path):
    import chromadb
    from chromadb.config import Settings

    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(
        path=str(path),
        settings=Settings(anonymized_telemetry=False, allow_reset=True),
    )


def _collection_names(client) -> set[str]:
    """Names of the collections (Chroma 0.5 returns objects, 0.6+ returns names)."""
    return {getattr(c, "name", c) for c in client.list_collections()}


class DenseSearch:
    """Build, save, load and query the dense vector index in ChromaDB."""

    def __init__(
        self,
        model_name: str = MODEL_NAME,
        model=None,
    ) -> None:
        self.model_name = model_name

        if model is None:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(model_name, device="cpu")

        self.model = model

        self.chunks: list[dict] = []

        self._embeddings: np.ndarray | None = None

        self.collection = None

        self._by_id: dict[str, dict] = {}

        self._provinces: dict[str, str] = {}

    def _remember(self, chunks: list[dict]) -> None:
        self.chunks = chunks
        self._by_id = {chunk["chunk_id"]: chunk for chunk in chunks}
        self._provinces = {
            str(chunk.get("province", "")).casefold(): str(chunk.get("province", ""))
            for chunk in chunks
        }

    def build(self, chunks: list[dict]) -> None:
        """Generate normalized embeddings for every chunk."""

        if not chunks:
            raise ValueError("Cannot index an empty dataset.")

        embeddings = self.model.encode(
            [chunk["text"] for chunk in chunks],
            batch_size=16,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=True,
        )

        self._embeddings = np.ascontiguousarray(embeddings, dtype=np.float32)

        self._remember(chunks)

    def save(
        self,
        index_path: Path = CHROMA_PATH,
        metadata_path: Path = METADATA_PATH,
    ) -> None:
        """Write the vectors to ChromaDB (replacing the old collection) and save
        the matching chunk metadata."""

        if self._embeddings is None:
            raise RuntimeError("Build the index before saving.")

        client = _client(index_path)

        # A fresh collection each time, so a rebuild never mixes old and new vectors.
        if COLLECTION_NAME in _collection_names(client):
            client.delete_collection(COLLECTION_NAME)

        collection = client.create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine", "model_name": self.model_name},
            embedding_function=None,
        )

        for start in range(0, len(self.chunks), ADD_BATCH):
            batch = self.chunks[start:start + ADD_BATCH]
            collection.add(
                ids=[chunk["chunk_id"] for chunk in batch],
                embeddings=self._embeddings[start:start + ADD_BATCH].tolist(),
                documents=[chunk["text"] for chunk in batch],
                metadatas=[
                    {field: str(chunk.get(field) or "") for field in FILTER_FIELDS}
                    for chunk in batch
                ],
            )

        self.collection = collection

        metadata_path.parent.mkdir(parents=True, exist_ok=True)

        with metadata_path.open("w", encoding="utf-8") as file:
            json.dump(
                {"model_name": self.model_name, "store": "chromadb",
                 "collection": COLLECTION_NAME, "chunks": self.chunks},
                file,
                ensure_ascii=False,
                indent=2,
            )

    def load(
        self,
        index_path: Path = CHROMA_PATH,
        metadata_path: Path = METADATA_PATH,
    ) -> None:
        """Open the ChromaDB collection and its chunk metadata."""

        with metadata_path.open("r", encoding="utf-8") as file:
            metadata = json.load(file)

        if metadata["model_name"] != self.model_name:
            raise ValueError("Embedding model does not match the index.")

        if metadata.get("store") != "chromadb" or not index_path.exists():
            raise FileNotFoundError(
                "The dense index is not in ChromaDB yet. "
                "Rebuild it with: python -m app.search.build_index"
            )

        chunks = metadata["chunks"]

        for chunk in chunks:
            Chunk.model_validate(chunk)

        collection = _client(index_path).get_collection(
            name=COLLECTION_NAME,
            embedding_function=None,
        )

        if collection.count() != len(chunks):
            raise ValueError("Vector database and metadata counts do not match.")

        self.collection = collection
        self._remember(chunks)

    def search(
        self,
        query: str,
        k: int = 5,
        province: str | None = None,
    ) -> list[dict]:
        """Return the top k semantically relevant chunks, optionally only from
        one province (filtered inside the vector database)."""

        if not query.strip() or k <= 0:
            return []

        if self.collection is None:
            raise RuntimeError("Build and save, or load, the index before searching.")

        where = None

        if province is not None:
            stored = self._provinces.get(province.strip().casefold())
            if stored is None:
                return []
            where = {"province": stored}

        query_embedding = self.model.encode(
            [query],
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )

        n_results = min(k, len(self.chunks))

        if n_results == 0:
            return []

        found = self.collection.query(
            query_embeddings=np.asarray(query_embedding, dtype=np.float32).tolist(),
            n_results=n_results,
            where=where,
            include=["distances"],
        )

        results = []

        for chunk_id, distance in zip(found["ids"][0], found["distances"][0], strict=False):
            chunk = self._by_id.get(chunk_id)
            if chunk is None:
                continue
            hit = chunk.copy()
            hit["score"] = 1.0 - float(distance)    # cosine similarity
            hit["rank"] = len(results) + 1
            results.append(hit)

        return results


if __name__ == "__main__":
    chunks = load_chunks(SAMPLE_PATH)

    engine = DenseSearch()

    engine.build(chunks)

    engine.save()

    print(f"Loaded chunks: {len(chunks)}")
    print(f"Stored vectors: {engine.collection.count()}")
    print(f"Vector database (ChromaDB): {CHROMA_PATH}")
    print(f"Metadata saved to: {METADATA_PATH}")

    query = "Where can I see a sacred Buddhist relic?"

    results = engine.search(query, k=5)

    print(f"\nQuery: {query}")
    print("\nTop 5 Dense Search results:\n")

    for hit in results:
        print(f"Rank: {hit['rank']}")
        print(f"Chunk ID: {hit['chunk_id']}")
        print(f"Place: {hit['place_name']}")
        print(f"Province: {hit['province']}")
        print(f"Score: {hit['score']:.4f}")
        print(f"Source: {hit['source_url']}")
        print(f"Text: {hit['text'][:150]}")
        print("-" * 60)
