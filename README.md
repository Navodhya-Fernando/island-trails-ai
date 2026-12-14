# Island Trails – Travel Assistant

NIBM HND Data Science · HNDDSFTM0605 Generative AI for Information Access · Group project, Case 2.

A travel assistant for Sri Lanka that answers questions about 70 tourist places from our own
documents, with a source for every fact (RAG). From Checkpoint 2 it becomes a LangGraph agent
with tools and a knowledge graph.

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

## Repository layout

| Folder | What | Owner |
|---|---|---|
| `ingest/` | download, extract, clean, chunk, PDF, report | Navodhya, Abhimani |
| `app/schemas.py` | shared data contracts – do not rename fields | everyone |
| `app/search/` | BM25, embeddings, hybrid search, reranker | Imashi |
| `app/llm/` | Groq client, prompts, answers, follow-ups | Thivyashini |
| `app/main.py` | FastAPI backend | Imashi |
| `ui/` | Gradio web screen | Hisney |
| `eval/` | test questions, scoring, data checks | Salaf, Savindi |
| `tests/` | pytest tests, run on every pull request | Savindi |

The full "How to run" section is completed before Checkpoint 1.

## Working rules

- One feature branch per task → pull request → review by someone from another team.
- Never commit to `main`, `.env` or any API key.
