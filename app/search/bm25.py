"""BM25 keyword search for Island Trails."""

from __future__ import annotations

import json
import re
from pathlib import Path

from rank_bm25 import BM25Okapi

from app.schemas import Chunk

ROOT_DIR = Path(__file__).resolve().parents[2]

SAMPLE_PATH = ROOT_DIR / "data" / "sample" / "chunks_sample.jsonl"

FULL_PATH = ROOT_DIR / "data" / "processed" / "chunks.jsonl"

BM25_INDEX_PATH = ROOT_DIR / "data" / "index" / "bm25_index.json"


def tokenize(text: str) -> list[str]:
    """Convert text into lowercase word tokens."""

    return re.findall(r"\b\w+\b", text.lower())


def load_chunks(path: Path) -> list[dict]:
    """Load and validate chunks from a JSONL file."""

    chunks = []

    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                chunk = json.loads(line)
                Chunk.model_validate(chunk)
                chunks.append(chunk)

    if not chunks:
        raise ValueError("The dataset contains no chunks.")

    return chunks


class BM25Search:
    """Build, save, load and query a BM25 search index."""

    def __init__(
        self,
        chunks: list[dict],
        tokenized_corpus: list[list[str]] | None = None,
    ) -> None:
        """Initialize the BM25 search index."""

        if not chunks:
            raise ValueError("Cannot index an empty dataset.")

        self.chunks = chunks

        if tokenized_corpus is None:
            self.tokenized_corpus = [
                tokenize(chunk["text"])
                for chunk in chunks
            ]
        else:
            if len(tokenized_corpus) != len(chunks):
                raise ValueError(
                    "Token and chunk counts do not match."
                )

            self.tokenized_corpus = tokenized_corpus

        self.index = BM25Okapi(self.tokenized_corpus)

    def save(
        self,
        path: Path = BM25_INDEX_PATH,
    ) -> None:
        """Save the tokenized corpus and chunk metadata."""

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        payload = {
            "chunks": self.chunks,
            "tokenized_corpus": self.tokenized_corpus,
        }

        with path.open("w", encoding="utf-8") as file:
            json.dump(
                payload,
                file,
                ensure_ascii=False,
                indent=2,
            )

    @classmethod
    def load(
        cls,
        path: Path = BM25_INDEX_PATH,
    ) -> BM25Search:
        """Restore BM25 from a saved tokenized corpus."""

        with path.open("r", encoding="utf-8") as file:
            payload = json.load(file)

        chunks = payload["chunks"]

        tokenized_corpus = payload["tokenized_corpus"]

        for chunk in chunks:
            Chunk.model_validate(chunk)

        return cls(
            chunks=chunks,
            tokenized_corpus=tokenized_corpus,
        )

    def search(
        self,
        query: str,
        k: int = 5,
        province: str | None = None,
    ) -> list[dict]:
        """Return the top k matching chunks."""

        query_tokens = tokenize(query)

        if not query_tokens or k <= 0:
            return []

        scores = self.index.get_scores(query_tokens)

        candidate_indices = [
            i
            for i, chunk in enumerate(self.chunks)
            if province is None
            or chunk["province"].casefold() == province.casefold()
        ]

        ranked_indices = sorted(
            candidate_indices,
            key=lambda i: scores[i],
            reverse=True,
        )

        results = []

        for rank, index in enumerate(
            ranked_indices[:k],
            start=1,
        ):
            hit = self.chunks[index].copy()

            hit["score"] = float(scores[index])
            hit["rank"] = rank

            results.append(hit)

        return results


if __name__ == "__main__":
    chunks = load_chunks(SAMPLE_PATH)

    engine = BM25Search(chunks)

    query = "What is the history of the Temple of the Tooth?"

    results = engine.search(query, k=5)

    print(f"Loaded chunks: {len(chunks)}")
    print(f"Query: {query}")
    print("\nTop 5 BM25 results:\n")

    for hit in results:
        print(f"Rank: {hit['rank']}")
        print(f"Chunk ID: {hit['chunk_id']}")
        print(f"Place: {hit['place_name']}")
        print(f"Province: {hit['province']}")
        print(f"Score: {hit['score']:.4f}")
        print(f"Source: {hit['source_url']}")
        print(f"Text: {hit['text'][:150]}")
        print("-" * 60)