
"""Dense semantic search using Sentence Transformers and FAISS."""

from __future__ import annotations

import json
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from app.schemas import Chunk
from app.search.bm25 import ROOT_DIR, SAMPLE_PATH, load_chunks

MODEL_NAME = "all-MiniLM-L6-v2"

INDEX_DIR = ROOT_DIR / "data" / "index"

INDEX_PATH = INDEX_DIR / "dense.faiss"

METADATA_PATH = INDEX_DIR / "dense_metadata.json"


class DenseSearch:
    """Build, save, load and query a dense vector index."""

    def __init__(
        self,
        model_name: str = MODEL_NAME,
    ) -> None:
        self.model_name = model_name

        self.model = SentenceTransformer(
            model_name,
            device="cpu",
        )

        self.chunks: list[dict] = []

        self.index: faiss.IndexFlatIP | None = None

    def build(self, chunks: list[dict]) -> None:
        """Generate normalized embeddings and build the FAISS index."""

        if not chunks:
            raise ValueError("Cannot index an empty dataset.")

        self.chunks = chunks

        texts = [
            chunk["text"]
            for chunk in chunks
        ]

        embeddings = self.model.encode(
            texts,
            batch_size=16,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=True,
        )

        embeddings = np.ascontiguousarray(
            embeddings,
            dtype=np.float32,
        )

        dimension = embeddings.shape[1]

        self.index = faiss.IndexFlatIP(dimension)

        self.index.add(embeddings)

    def save(
        self,
        index_path: Path = INDEX_PATH,
        metadata_path: Path = METADATA_PATH,
    ) -> None:
        """Save the FAISS index and its matching chunk metadata."""

        if self.index is None:
            raise RuntimeError("Build the index before saving.")

        index_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        metadata_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        faiss.write_index(
            self.index,
            str(index_path),
        )

        metadata = {
            "model_name": self.model_name,
            "chunks": self.chunks,
        }

        with metadata_path.open(
            "w",
            encoding="utf-8",
        ) as file:
            json.dump(
                metadata,
                file,
                ensure_ascii=False,
                indent=2,
            )

    def load(
        self,
        index_path: Path = INDEX_PATH,
        metadata_path: Path = METADATA_PATH,
    ) -> None:
        """Load an existing FAISS index and its chunk metadata."""

        with metadata_path.open(
            "r",
            encoding="utf-8",
        ) as file:
            metadata = json.load(file)

        if metadata["model_name"] != self.model_name:
            raise ValueError("Embedding model does not match the index.")

        chunks = metadata["chunks"]

        for chunk in chunks:
            Chunk.model_validate(chunk)

        index = faiss.read_index(str(index_path))

        if not isinstance(index, faiss.IndexFlatIP):
            raise TypeError("Expected an IndexFlatIP index.")

        if index.ntotal != len(chunks):
            raise ValueError("Index and metadata counts do not match.")

        expected_dimension = self.model.encode(
            "dimension check",
            convert_to_numpy=True,
        ).shape[-1]

        if index.d != expected_dimension:
            raise ValueError("Index embedding dimensions do not match.")

        self.index = index
        self.chunks = chunks

    def search(
        self,
        query: str,
        k: int = 5,
        province: str | None = None,
    ) -> list[dict]:
        """Return the top k semantically relevant chunks."""

        if not query.strip() or k <= 0:
            return []

        if self.index is None:
            raise RuntimeError("Build or load the index before searching.")

        query_embedding = self.model.encode(
            [query],
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )

        query_embedding = np.ascontiguousarray(
            query_embedding,
            dtype=np.float32,
        )

        search_count = (
            self.index.ntotal
            if province is not None
            else min(k, self.index.ntotal)
        )

        if search_count == 0:
            return []

        scores, indices = self.index.search(
            query_embedding,
            search_count,
        )

        results = []

        for score, index in zip(scores[0], indices[0]):
            if index < 0:
                continue

            chunk = self.chunks[int(index)]
            
        for score, index in zip(scores[0], indices[0]):
            if index < 0:
                continue

            chunk = self.chunks[int(index)]

            if (
                province is not None
                and chunk["province"].casefold() != province.casefold()
            ):
                continue

            hit = chunk.copy()

            hit["score"] = float(score)

            hit["rank"] = len(results) + 1

            results.append(hit)

            if len(results) >= k:
                break

        return results


if __name__ == "__main__":
    chunks = load_chunks(SAMPLE_PATH)

    engine = DenseSearch()

    engine.build(chunks)

    engine.save()

    print(f"Loaded chunks: {len(chunks)}")
    print(f"Index dimensions: {engine.index.d}")
    print(f"Stored vectors: {engine.index.ntotal}")
    print(f"Index saved to: {INDEX_PATH}")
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
