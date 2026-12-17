"""Gradio frontend for the Island Trails Travel Assistant.

Run:  python -m ui.app   (then open http://127.0.0.1:7860)
The whole screen fits the browser window; only the conversation and source list scroll.
"""

from __future__ import annotations

import logging
from pathlib import Path

import gradio as gr

from app.schemas import PROVINCES, AskRequest
from ui import guide
from ui.api_client import ask_backend, error_response, using_mock
from ui.components import (
    header_html,
    link_citations,
    sources_html,
    unlink_citations,
    window_bar,
)
from ui.messages import (
    LEGACY_ERROR_PREFIX,
    LEGACY_REFUSED_PREFIX,
    SOCIAL_MESSAGES,
    canonical_answer,
    is_error_message,
    present,
    social_reply,
)
from ui.photos import answer_photo, route_photos, strip_photos
from ui.regions import region_css, wall_html
from ui.route_map import MAP_HEAD, map_html

try:  # read API_URL / USE_MOCK_API from .env when python-dotenv is installed
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None
if load_dotenv is not None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")

ALL = "ALL"
# The glass look is designed for light mode; switch Gradio to it on first load.
FORCE_LIGHT_JS = """() => {
  const u = new URL(window.location.href);
  if (u.searchParams.get('__theme') !== 'light') {
    u.searchParams.set('__theme', 'light');
    window.location.replace(u.href);
  }
}"""
REFUSED_PREFIX = LEGACY_REFUSED_PREFIX
ERROR_PREFIX = LEGACY_ERROR_PREFIX
log = logging.getLogger("island_trails.ui")
EXAMPLES = [
    "What is special about Sigiriya?",
    "How do I get to Nine Arches Bridge?",
    "When is the Kandy Esala Perahera?",
    "Plan a route from the Temple of the Tooth to Sigiriya and Dambulla",
]
CHAT_PLACEHOLDER = (
    "## ආයුබෝවන්! I'm Guide අයියා.\n"
    "Ask me about a temple, a beach, a national park or a hill-country town. "
    "Choose a region to explore, or ask about a specific attraction anywhere on the island."
)


def create_theme() -> gr.themes.Base:
    """Light theme; colours and type are finished in theme.css."""
    return gr.themes.Base(
        primary_hue="emerald",
        neutral_hue="stone",
        font=[gr.themes.GoogleFont("Figtree"), "system-ui", "sans-serif"],
        radius_size="md",
    )


def region_choices() -> list[tuple[str, str]]:
    return [("All of Sri Lanka", ALL)] + [
        (name, code) for code, name in PROVINCES.items() if code != "GEN"
    ]


def _strip_prefix(message: dict) -> dict:
    content = message["content"]
    if message["role"] == "assistant" and isinstance(content, str):
        content = strip_photos(content)
        content = unlink_citations(content)
    return {"role": message["role"], "content": content}


def clean_history(history: list[dict]) -> list[dict]:
    """Exclude failed exchanges from backend conversation history."""
    cleaned = []

    for message in history:
        content = message.get("content", "")

        if (
            message["role"] == "assistant"
            and isinstance(content, str)
            and (is_error_message(content) or content in SOCIAL_MESSAGES.values())
        ):
            if cleaned and cleaned[-1]["role"] == "user":
                cleaned.pop()
            continue

        turn = _strip_prefix(message)
        if turn["role"] == "assistant" and isinstance(turn["content"], str):
            question = cleaned[-1]["content"] if cleaned and cleaned[-1]["role"] == "user" else ""
            turn["content"] = canonical_answer(turn["content"], question)
        cleaned.append(turn)

    return cleaned


def respond(question: str, history: list[dict], province: str):
    """Show the question at once, then the answer, its sources and Guide Aiya's reaction."""
    question = (question or "").strip()
    history = history or []
    if not question:
        yield "", history, gr.skip(), gr.skip(), gr.skip()
        return

    pending = history + [{"role": "user", "content": question}]
    social = social_reply(question)
    if social is not None:
        final = pending + [{"role": "assistant", "content": social}]
        yield "", final, sources_html([], state="social"), guide.for_state("social"), ""
        return

    yield "", pending, sources_html([], state="searching"), guide.thinking(), ""

    try:
        request = AskRequest(
            question=question,
            history=clean_history(history),
            province=None if province in (None, "", ALL) else province,
        )
        response = ask_backend(request)
    except Exception as exc:  # noqa: BLE001 - the UI boundary must recover safely
        log.warning("ui_unexpected_failure exception_type=%s", type(exc).__name__)
        response = error_response("unexpected")

    presentation = present(question, response)
    state = presentation.state
    answer = link_citations(presentation.answer, response["sources"])
    route = response.get("route")
    if state in ("route", "estimate"):
        answer = route_photos(route, history) + answer
    elif state == "answer":
        answer = answer_photo(response["sources"], history) + answer
    final = pending + [{"role": "assistant", "content": answer}]
    yield (
        question if state == "error" else "",
        final,
        sources_html(response["sources"], latency_ms=response.get("latency_ms"), state=state),
        guide.for_state(state),
        map_html(route),
    )


def clear_all():
    return "", [], sources_html([]), guide.ready(), ""


def change_region(code: str):
    return wall_html(code), guide.guide_html("waving", guide.region_message(code))


def _fill(text: str):
    return lambda: text


def build_app() -> gr.Blocks:
    css = Path(__file__).with_name("theme.css").read_text(encoding="utf-8")
    css += region_css() + guide.guide_css()
    avatar = guide.GUIDE_DIR / "avatar.png"

    with gr.Blocks(
        title="Guide අයියා · Island Trails",
        theme=create_theme(),
        css=css,
        fill_height=True,
        fill_width=True,
        js=FORCE_LIGHT_JS,
        head=MAP_HEAD,
    ) as demo:
        wall = gr.HTML(wall_html(ALL), elem_classes="it-bare")
        gr.HTML(header_html(using_mock()), elem_classes="it-bare")

        with gr.Row(elem_id="it-main"):
            with gr.Column(scale=0, min_width=240, elem_id="it-left"):
                province = gr.Radio(
                    choices=region_choices(),
                    value=ALL,
                    label="Regions",
                    elem_id="it-regions",
                )
                guide_panel = gr.HTML(guide.welcome(), elem_classes="it-bare",
                                      elem_id="it-guide-box")

            with gr.Column(scale=5, min_width=420, elem_id="it-center"):
                gr.HTML(window_bar("Chat with Guide අයියා"), elem_classes="it-bare")
                chatbot = gr.Chatbot(
                    type="messages",
                    show_label=False,
                    allow_tags=False,
                    elem_id="it-chat",
                    placeholder=CHAT_PLACEHOLDER,
                    avatar_images=(None, str(avatar)),
                )
                route_map = gr.HTML("", elem_classes="it-bare", elem_id="it-map-box")
                with gr.Row(elem_id="it-chips"):
                    chips = [gr.Button(t, size="sm", elem_classes="it-chip")
                             for t in EXAMPLES]
                with gr.Row(elem_id="it-composer"):
                    question = gr.Textbox(
                        placeholder="Ask about Sri Lankan attractions or travel routes…",
                        show_label=False,
                        container=False,
                        lines=1,
                        max_lines=3,
                        scale=8,
                        autofocus=True,
                    )
                    send = gr.Button("Ask", variant="primary", scale=0, elem_id="it-send")
                    clear = gr.Button("New chat", scale=0, elem_id="it-clear")

            with gr.Column(scale=2, min_width=280, elem_id="it-side-col"):
                sources_panel = gr.HTML(sources_html([]), elem_classes="it-bare")

        outputs = [question, chatbot, sources_panel, guide_panel, route_map]
        io = {"fn": respond, "inputs": [question, chatbot, province], "outputs": outputs}
        province.change(change_region, inputs=province, outputs=[wall, guide_panel],
                        show_progress="hidden")
        send.click(**io, show_progress="hidden")
        question.submit(**io, show_progress="hidden")
        for chip, text in zip(chips, EXAMPLES, strict=True):
            chip.click(_fill(text), outputs=question).then(**io, show_progress="hidden")
        clear.click(clear_all, outputs=outputs)
        chatbot.clear(clear_all, outputs=outputs)

    return demo


if __name__ == "__main__":
    build_app().launch(server_name="127.0.0.1", server_port=7860)
