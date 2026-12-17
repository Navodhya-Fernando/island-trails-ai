# Checkpoint 1 demo: Friday 18 December, on campus

From the Checkpoint Demo Guide: **7 minutes of demo, then about 5 minutes of questions**. One of us
runs it live on localhost on the classroom screen. Slides are not needed. The lecturer may ask
**any member** how the current version works, so everyone should read this page and the README.

## Before we leave (Thursday night)

- [ ] Everyone has pulled `main` and can explain the five steps below.
- [ ] The demo laptop starts everything from the README (below), with no extra steps.
- [ ] A **screen recording** of the whole demo, as a backup if something fails on the day.
- [ ] Laptop, charger and a **phone hotspot** (Groq, OSRM and the map need the internet).
- [ ] `.env` holds the Groq key and is **never shown on screen**: don't open it, don't `cat` it,
      and close any editor tab with it.
- [ ] The latest code is pushed to GitHub.

## Start-up (before our turn, following the README)

```bash
source .venv/bin/activate
uvicorn app.main:app --port 8010    # terminal 1: the API
python -m ui.app                    # terminal 2: the app, http://127.0.0.1:7860
```

Keep a third terminal open in the repo folder for steps 1 and 2. Ask one question in the app before
our turn so the models are loaded.

## The demo, in the guide's order (about 6 minutes)

| # | The guide asks for | What we do | Time |
|---|---|---|---|
| 1 | Documents ingested by a script, and how many chunks | Show `ingest/run.py` and its summary: `python -m ingest.run --offline` (rebuilds from the download cache, prints documents and chunks per province). Then `wc -l data/processed/chunks.jsonl`: **1,649 chunks** from 70 places plus the SLTDA reports. | 1 min |
| 2 | Hybrid search: top results from keyword and vector search, combined | `python -m app.search.show "Can I go whale watching in Mirissa?" --region Southern` prints the BM25 top 5, the ChromaDB top 5, the combined list (RRF, showing which search found each chunk) and the reranked top 5. | 1 min |
| 3 | An answer from the model using the passages, citing the source and section | Ask the same question in the app. Point at the **[1]** in the answer and the source card: place, **section** and website. Then the follow-up: ask about Jaffna Fort, then "Who originally built the fort, and which colonial powers later expanded it?" | 1.5 min |
| 4 | A refusal | "What is the water temperature at Keerimalai today?" → **"I could not find this in the documents."** | 30 s |
| 5 | Runs on our computer, started from the README | Show the README's Quick start and Run sections: that is exactly how it was started. | 30 s |
| + | (if time) | "How do I get to Sigiriya?" → it asks where we start → "I'm staying in Negombo" → route on the live map. | 1 min |

## The one minute: what works, what doesn't, what's next

**Works:** ingestion of 70 places into 1,649 chunks with metadata; hybrid search (BM25 + ChromaDB
with a region filter, fused and reranked); answers that cite their source and section, and refuse
when the documents don't say; follow-up questions; a route tool with a live map. On our 36-question
test set, Recall@5 is 1.00 and MRR 0.93, and 5 of 5 tool tasks pass.

**Doesn't work yet:** tool choice is fixed rules in `/ask`, not an agent; no knowledge graph or
SPARQL yet; no action tool that asks to confirm; answer quality is not scored yet (only retrieval
and tools); answers need Groq online (there is an extractive backup).

**Next, for Checkpoint 2:** a LangGraph agent choosing between at least three tools; a knowledge
graph of places queried with SPARQL; an action tool that confirms before it changes anything; and
evaluation numbers compared with a simple baseline (BM25 only).

## Questions they may ask (and short answers)

- *Why hybrid search?* Keyword search finds exact names like "Keerimalai"; vector search finds
  meaning like "where can I see whales". Fusion keeps what either finds; the reranker orders them.
- *What is RRF?* Each chunk scores 1 / (60 + its rank) in each list, summed. No score scaling needed.
- *Where is the vector database?* ChromaDB, stored in `data/index/chroma`; the region filter is a
  metadata filter inside it.
- *How do you stop made-up answers?* The model only sees the top 3 chunks and must cite them; any
  sentence without a valid citation is dropped, and with none left it refuses.
- *How big are the chunks?* About 1,200 characters, split per section and never mid-sentence,
  with up to 200 characters of overlap from the chunk before. Each keeps its place, province,
  source URL and section (for PDFs, the page) as metadata: that is what the citation shows.
