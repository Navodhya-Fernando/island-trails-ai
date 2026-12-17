# Richmond Castle Wikivoyage correction (PR #32)

The WST-05 source is a city-wide Kalutara Wikivoyage article. It was originally indexed under Richmond Castle without narrowing the scope. The extraction filter now keeps dedicated Richmond Castle headings and castle-led listings with contiguous, clearly signalled continuation paragraphs. Other listings reset the context. The change is scoped to WST-05 Wikivoyage, not other places or source types.

## Archived corpus migration

Live Wikivoyage retrieval was reported blocked (HTTP 403) and the raw cache was unavailable to this review. To avoid a new download or unrelated corpus churn, the committed December 12 source chunks at Checkpoint 1 were used as the input for this targeted migration. Consecutive sections were reconstructed, including removal of the duplicate Calido Beach overlap. The new filter and current `chunk_document` produced one replacement chunk. The original URL, title, place metadata and download date were retained. All 1,648 unrelated chunks are byte-for-byte unchanged.

- WST-05 Wikivoyage: 8 chunks -> 1.
- Western: 144 chunks -> 137.
- Full corpus: 1,656 chunks -> 1,649.
- Source word totals in the ingestion report were adjusted from the reconstructed archived sections (487 -> 59 words, excluding repeated chunk overlap); raw source word totals should be reconfirmed on the next complete ingestion.
- Sample corpus and historical evaluation reports remain unchanged; they describe earlier snapshots.

## Deploy and verify

After pulling, rebuild both local indexes using `python -m app.search.build_index` and restart the API. Do not run a province-only ingestion against the default full-corpus output: it would replace the full dataset with a subset. A fresh full ingestion using complete cached or live sources can reproduce the filter once source access is available.

The filter is deliberately conservative for mixed city listings; new wording or page structures may need additional fixtures. There has been no live source refresh or new fact verification in this correction.
