# Island Trails – Travel Assistant

NIBM HND Data Science · HNDDSFTM0605 Generative AI for Information Access · Group project, Case 2.

A travel assistant for Sri Lanka, presented by **Guide අයියා**. It answers questions about 70
tourist places from our own documents, with a source for every fact (RAG), and plans driving
routes between places on a live map. From Checkpoint 2 it becomes a LangGraph agent with tools
and a knowledge graph.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then fill in your own values
```

## Data pipeline

```bash
python -m ingest.run --sample      # 6 places  -> data/sample/chunks_sample.jsonl (development sample)
python -m ingest.run               # all places -> data/processed/chunks.jsonl + ingest_report.csv
python -m ingest.run --offline     # rebuild chunks from the download cache, no internet needed
```

Sources come from `data/places/*.csv` (one file per province) and `data/documents.csv`
(documents not tied to one place, e.g. SLTDA reports). Downloads are cached in `data/raw/`
(not committed). Wikipedia and Wikivoyage are read through the MediaWiki API.

Coordinates and a photo (with author and licence) for every place:

```bash
python -m ingest.place_meta        # -> data/places/place_meta.csv
```

It uses the Wikipedia coordinates, then OpenStreetMap (Nominatim, free, no key) for places
Wikipedia has none for, and prints a "Please check" list. Correct any place by hand in
`data/places/coords_manual.csv` (`place_id,latitude,longitude,note`), which always wins.

## Run the assistant

```bash
python -m app.search.build_index   # BM25 index + embeddings into ChromaDB, from data/processed/chunks.jsonl
uvicorn app.main:app --reload --port 8010   # API on http://127.0.0.1:8010 (docs at /docs)
python -m ui.app                            # Gradio screen on http://127.0.0.1:7860
python -m app.search.show "Can I go whale watching in Mirissa?" --region Southern
#   prints each search step: keyword (BM25) top 5, vector (ChromaDB) top 5, combined, reranked
```

Run the API and the UI in two terminals. The UI calls the API at `API_URL` from `.env`
(`http://127.0.0.1:8010`). Leave `API_URL` empty, or set `USE_MOCK_API=1`, to use the mock
answers in `ui/mock_api.py` instead.

Local metrics now start automatically with the API at `http://127.0.0.1:9464/metrics`.
Set `OBSERVABILITY_ENABLED=0` in the root `.env` or process environment to disable them.
The Checkpoint 1 demo plan is in [docs/checkpoint-1-demo.md](docs/checkpoint-1-demo.md).
See [developer observability](docs/observability.md) to start Prometheus, Grafana and the console.

**Search.** Hybrid retrieval: BM25 and dense search (all-MiniLM-L6-v2 embeddings) fused with
reciprocal rank fusion, then a cross-encoder reranker. The embeddings are stored in **ChromaDB**,
an open-source vector database that runs inside our app with its data in `data/index/chroma`
(no server, account or cost). The region filter is a metadata filter inside the vector database.
After pulling this change once, rebuild the indexes: `python -m app.search.build_index`.

**Why port 8010:** port 8000 is the default for many other apps (and Docker projects). If one of
them is running, requests to `localhost:8000` reach it instead of our API and every question
fails with `404 Not Found`. If 8010 is busy too, pick another port and change `API_URL` to match.
To stop a stuck API: `pkill -f "uvicorn app.main"`.

`POST /ask` takes `{"question": ..., "province": "CEN" or "Central" (optional), "history": []}` and
returns a cited answer with `sources`, or `"I could not find this in the documents."` with
`refused: true`. `GET /health` says whether the search indexes are built.

**Answers** are written by Groq (`app/llm/answer.py`, model from `GROQ_MODEL`), using only the
retrieved chunks; every sentence must end with a valid `[n]` citation or the answer is refused.
Put your `GROQ_API_KEY` in `.env`. If Groq cannot be used (no key, no internet, an API error),
the API answers with the backup in `app/llm/extractive.py`, which quotes the documents directly,
and lists `extractive_backup` under tool calls. **Follow-up questions** ("how do I get there?")
are first rewritten into a standalone question by Groq (`app/llm/rewrite.py`), shown as a
`rewrite_question` tool call.

**Routes.** A question that asks for a route and names two or more of our places, e.g.
*"Plan a route from the Temple of the Tooth to Sigiriya and Dambulla"*, is answered by the route
tool (`app/route.py`) instead of document search: the best driving order with distances and
times, a `plan_route` entry in `tool_calls`, and a `route` the UI draws on a live map. Short
names work too ("Kandy", "Galle", "Ella", "Dambulla").

**Directions.** "How do I get to Sigiriya?" (or a follow-up like "How do I get there?") makes
Guide අයියා ask where the traveller is starting from. The reply ("I'm staying in Negombo") is looked
up among our places or on OpenStreetMap (Nominatim, free, no key) and the route is drawn on the
map (`app/directions.py`). "How do I get to Sigiriya from Colombo?" routes straight away. The API
stays stateless: it recognises its own question in the chat history.

- `POST /route` takes `{"places": ["CEN-01", "Sigiriya", ...]}` (ids or names, first is the start).
- Road distances come from the free OSRM service (OpenStreetMap roads, no key). If it cannot be
  reached, the order and times are estimated from straight-line distances, and the answer says so.
- The map uses Leaflet and OpenStreetMap tiles (© OpenStreetMap contributors), so it needs internet.

## The screen

`ui/app.py` builds the Gradio screen; the look is plain CSS in `ui/theme.css`.

- `ui/guide.py`: Guide අයියා's poses (`ui/assets/guide/*.webp`) and speech bubble. Regional outfits
  can be added as `ui/assets/guide/<REGION>/<pose>.webp`.
- `ui/regions.py`: each province's colours, greeting and drawn landscape.
- `ui/route_map.py`: the live route map.
- Layouts for desktop (one screen, no scrolling), tablet and phone.

## Repository layout

| Folder | What | Owner |
|---|---|---|
| `ingest/` | download, extract, clean, chunk, PDF, report | Navodhya, Abhimani |
| `app/schemas.py` | shared data contracts – do not rename fields | everyone |
| `app/search/` | BM25, embeddings, hybrid search, reranker | Imashi |
| `app/llm/` | Groq client, prompts, answers, follow-ups | Thivyashini |
| `app/main.py` | FastAPI backend | Imashi |
| `app/route.py` | route tool (OSRM + offline estimate) | Navodhya |
| `ui/` | Gradio web screen (Guide අයියා, map) | Hisney |
| `eval/` | test questions, scoring, data checks | Salaf, Savindi |
| `tests/` | pytest tests, run on every pull request | Savindi |

## Evaluation

`eval/questions.csv` has 36 test cases: 16 normal, 5 multi-hop, 5 that the documents cannot
answer, 5 tool tasks and 5 follow-ups (each follow-up names the question it follows).

```bash
python -m eval.retrieval_eval      # Recall@5 and MRR (normal, multi-hop, follow-up questions)
python -m eval.compare_retrieval   # BM25 vs hybrid vs hybrid + reranker
python -m eval.tool_eval           # tool tasks: right tool and places; response time (needs the API)
```

Results are saved in `eval/results/`.

## Licences

All tools and data are free (R9).

| Component | Licence |
|---|---|
| FastAPI, Pydantic, BeautifulSoup | MIT |
| Gradio, sentence-transformers, rank-bm25, ChromaDB, trafilatura, requests, Groq Python SDK | Apache 2.0 |
| Embedding model all-MiniLM-L6-v2, cross-encoder reranker | Apache 2.0 |
| Groq API (model `openai/gpt-oss-20b`, Apache 2.0) | free tier |
| Leaflet (map), OSRM (routing) | BSD 2-Clause |
| Wikipedia and Wikivoyage text | CC BY-SA 4.0 (attributed by source links) |
| OpenStreetMap data (map tiles, routes, geocoding) | ODbL, © OpenStreetMap contributors |
| Wikimedia Commons photos | each photo's own licence, shown with its credit |
| SLTDA and official tourism pages | public documents, cited by link |

## Working rules

- One feature branch per task → pull request → review by someone from another team.
- Never commit to `main`, `.env` or any API key.
