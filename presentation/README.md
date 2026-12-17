# Presentation

The Checkpoint 1 deck: five slides in the Guide අයියා style. Slide 4 embeds the running chatbot,
so the deck only works locally, which keeps our API and the developer console off the internet.

| Slide | File |
|---|---|
| 1. Title and team | `index.html` |
| 2. How it works: the pipeline, the route tool, why we built it this way | `architecture.html` |
| 3. System architecture: what runs where (offline build, localhost, online services, monitoring) | `system.html` |
| 4. Live demonstration: the app inside the slide, with the demo questions card | `live-demo/index.html` |
| 5. How we test it: the 36-question set and the 17 Dec results | `results.html` |

```bash
# 1. the app (two terminals, as usual)
uvicorn app.main:app --reload --port 8010
python -m ui.app
# 2. the deck (a third terminal)
python presentation/serve.py
```

Open http://127.0.0.1:8090 and press **F** for fullscreen.

`serve.py` serves only `presentation/` on 127.0.0.1, plus `/api/results`: the results slide reads
`eval/questions.csv` and the newest `eval/results/retrieval_<date>.csv` and `tool_eval_<date>.csv`
from it, so it always shows the latest run. Nothing else in the repo (such as `.env`) is served.
With plain `python -m http.server ... --directory presentation` the deck still works, and the
results slide shows the saved figures from 17 Dec.

On the system architecture slide, → walks one question through the system in 9 steps (each part
lights up and a dot follows the request); after the last step → goes on to the demo. → / Space / PageDown moves forward,
← / PageUp goes back, or click the ‹ › buttons at the bottom left. `deck.css` and `deck.js` hold the shared look and keys.

## The live demonstration slide

| Key (when the slide has focus) | Does |
|---|---|
| → / PageDown / Space, ← / PageUp | next / previous slide (set with `?next=...&prev=...`) |
| F | fullscreen |
| D | focus mode: the app fills the slide, for reading answers and maps |
| Q | the demo questions card: the brief's five question types (normal, follow-up, multi-hop, cannot answer, tool task) plus the metadata filter; click to copy. `?card=1` opens it on load |
| R | reload the app |
| Esc | leave focus mode |

The keys stay with the slide until you click into the app; while you type there, every key goes to
the app. Click anywhere outside the app window (or use ‹ ›) to give the keys back to the slide. Inside another deck that frames this page, navigation is also
sent to the parent as `postMessage({type: "island-trails:navigate", direction})`.

`?app=` can point at another local port (only `127.0.0.1` / `localhost` are accepted). If the app
is not running, the slide says so and offers **Try again** and **Open application**. The mascot
images in `live-demo/assets/` are copies of `ui/assets/guide/`. The chatbot code is not changed.
