# Presentation

`live-demo/` is the Checkpoint 1 live demonstration slide: Guide අයියා on the left, the running
chatbot embedded on the right. It only works locally, which keeps our API and the developer
console off the internet.

```bash
# 1. the app (two terminals, as usual)
uvicorn app.main:app --reload --port 8010
python -m ui.app
# 2. the slide (a third terminal)
python -m http.server 8090 --bind 127.0.0.1 --directory presentation/live-demo
```

Open http://127.0.0.1:8090 and press **F** for fullscreen.

| Key (when the slide has focus) | Does |
|---|---|
| → / PageDown / Space, ← / PageUp | next / previous slide (set with `?next=...&prev=...`) |
| F | fullscreen |
| D | focus mode: the app fills the slide, for reading answers and maps |
| Q | the demo questions card: the brief's five question types (normal, follow-up, multi-hop, cannot answer, tool task) plus the metadata filter; click to copy. `?card=1` opens it on load |
| R | reload the app |
| Esc | leave focus mode |

While you type in the app, every key goes to the app. Click anywhere outside the app window to
give the keys back to the slide. Inside another deck that frames this page, navigation is also
sent to the parent as `postMessage({type: "island-trails:navigate", direction})`.

`?app=` can point at another local port (only `127.0.0.1` / `localhost` are accepted). If the app
is not running, the slide says so and offers **Try again** and **Open application**. The mascot
images in `assets/` are copies of `ui/assets/guide/`. The chatbot code is not changed.
