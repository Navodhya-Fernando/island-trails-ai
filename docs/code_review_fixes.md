# Code review fixes (AI-assisted)

First pass on a separate branch, based on the 15 December merge. ChatGPT assisted with reviewing the code and drafting these changes; team review and verification are required.

- Explicit named attractions override a conflicting sidebar filter; general discovery retains it. Conflicting requests restrict evidence to matched catalog IDs. This is a conservative interim policy, not full entity linking. The existing route name matcher has aliases and may overmatch. Explicit geographic wording and multi-region discovery need further testing.
- Suppress photos from the known shared Buddhist attractions directory. A proper section-level association model is still required.
- Skip unnecessary rewriting for named attractions without common context references; log rewrite failures and distinguish refusal reasons in backend logs.
- Remove a redundant FAISS loop and add regression tests.
- Frontend technical error handling is owned by PR #27; do not overwrite it.
- Full telemetry, quota collection, semantic citation checks, metadata migration and live benchmark verification remain pending.

No live provider or local test execution was performed by ChatGPT for this commit. Run Ruff and pytest and test with the actual corpus before merging.

## Live-test follow-up (16 December)

The developer reported Ruff clean and 104 tests passing before the second batch. Live screenshots confirmed cross-region Sigiriya retrieval and directions follow-up, but exposed citation-only bullets and Colombo resolving to the National Museum. The second batch normalizes post-punctuation citations, rejects orphan citations, distinguishes exact attraction origins from towns, removes explicit origins from destination matching, and resolves sidebar-relative discovery against the selected province. New tests need to run in CI and locally. The source panel remains latest-response-only; per-answer source navigation and the separate developer console are deferred.
