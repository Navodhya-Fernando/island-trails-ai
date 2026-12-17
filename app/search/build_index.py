"""Build both Island Trails search indexes."""

from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter

from app.search.bm25 import (
    BM25_INDEX_PATH,
    FULL_PATH,
    SAMPLE_PATH,
    BM25Search,
    load_chunks,
)
from app.search.dense import (
    INDEX_PATH,
    METADATA_PATH,
    DenseSearch,
)


def build_indexes(dataset_path: Path) -> None:
    """Build and save BM25 and dense search indexes."""

    start = perf_counter()

    print(f"Dataset: {dataset_path}")

    chunks = load_chunks(dataset_path)

    chunk_ids = [
        chunk["chunk_id"]
        for chunk in chunks
    ]

    if len(chunk_ids) != len(set(chunk_ids)):
        raise ValueError(
            "Dataset contains duplicate chunk IDs."
        )

    print(f"Validated chunks: {len(chunks)}")

    print("\nBuilding BM25 index...")

    bm25 = BM25Search(chunks)
    bm25.save()

    print("BM25 index saved.")

    print("\nBuilding dense index (embeddings into ChromaDB)...")

    dense = DenseSearch()
    dense.build(chunks)
    dense.save()

    print(f"Dense index saved: {dense.collection.count()} vectors in ChromaDB.")

    elapsed = perf_counter() - start

    print("\nIndex build completed successfully.")
    print(f"Total chunks: {len(chunks)}")
    print(f"BM25 index: {BM25_INDEX_PATH}")
    print(f"Vector database (ChromaDB): {INDEX_PATH}")
    print(f"Dense metadata: {METADATA_PATH}")
    print(f"Build time: {elapsed:.2f} seconds")


def main() -> None:
    """Select a dataset and build both indexes."""

    parser = argparse.ArgumentParser(
        description="Build Island Trails search indexes."
    )

    parser.add_argument(
        "--sample",
        action="store_true",
        help="Build indexes using the sample dataset.",
    )

    args = parser.parse_args()

    if args.sample:
        dataset_path = SAMPLE_PATH

    elif FULL_PATH.is_file():
        dataset_path = FULL_PATH

    else:
        print(
            "Full dataset unavailable. "
            "Using sample dataset."
        )

        dataset_path = SAMPLE_PATH

    build_indexes(dataset_path)


if __name__ == "__main__":
    main()