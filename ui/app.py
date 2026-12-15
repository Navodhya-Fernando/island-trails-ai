"""Gradio frontend for the Island Trails Travel Assistant.

Run:  python -m ui.app   (then open http://127.0.0.1:7860)
The whole screen fits the browser window; only the conversation and source list scroll.
"""

from __future__ import annotations

from pathlib import Path

import gradio as gr

from app.schemas import PROVINCES, AskRequest
from ui.api_client import ask_backend, using_mock
from ui.components import ASSETS, header_html, sources_html
from ui.regions import region_css, scene_html

try:  # read API_URL / USE_MOCK_API from .env when python-dotenv is installed
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None
if load_dotenv is not None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")

ALL = "ALL"
REFUSED_PREFIX = "**Not in my documents.** "
EXAMPLES = [
    "What is special about Sigiriya?",
    "How do I get to Nine Arches Bridge?",
    "When is the Kandy Esala Perahera?",
]
CHAT_PLACEHOLDER = (
    "## ආයුබෝවන්! I'm Guide අයියා.\n"
    "Ask me about a temple, a beach, a national park or a hill-country town. "
    "Pick a region on the left and I'll keep to that part of the island."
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
        content = content.removeprefix(REFUSED_PREFIX)
    return {"role": message["role"], "content": content}


def respond(question: str, history: list[dict], province: str):
    """Show the question at once, then the answer and its sources."""
    question = (question or "").strip()
    history = history or []
    if not question:
        yield "", history, gr.skip()
        return

    pending = history + [{"role": "user", "content": question}]
    yield "", pending, gr.skip()

    request = AskRequest(
        question=question,
        history=[_strip_prefix(m) for m in history],
        province=None if province in (None, "", ALL) else province,
    )
    response = ask_backend(request)

    answer = response["answer"]
    if response["refused"]:
        answer = REFUSED_PREFIX + answer
    final = pending + [{"role": "assistant", "content": answer}]
    yield "", final, sources_html(response["sources"], response["tool_calls"])


def clear_all():
    return "", [], sources_html([])


def _fill(text: str):
    return lambda: text


def build_app() -> gr.Blocks:
    css = Path(__file__).with_name("theme.css").read_text(encoding="utf-8")
    css += region_css()
    guide = ASSETS / "guide-aiya.svg"

    with gr.Blocks(
        title="Guide අයියා · Island Trails",
        theme=create_theme(),
        css=css,
        fill_height=True,
        fill_width=True,
    ) as demo:
        gr.HTML(header_html(using_mock()), elem_classes="it-bare")

        with gr.Row(elem_id="it-main"):
            with gr.Column(scale=0, min_width=210, elem_id="it-regions-col"):
                province = gr.Radio(
                    choices=region_choices(),
                    value=ALL,
                    label="Regions",
                    elem_id="it-regions",
                )

            with gr.Column(scale=5, min_width=420, elem_id="it-center"):
                scene = gr.HTML(scene_html("ALL"), elem_classes="it-bare")
                chatbot = gr.Chatbot(
                    type="messages",
                    show_label=False,
                    allow_tags=False,
                    elem_id="it-chat",
                    placeholder=CHAT_PLACEHOLDER,
                    avatar_images=(None, str(guide)),
                )
                with gr.Row(elem_id="it-chips"):
                    chips = [gr.Button(t, size="sm", elem_classes="it-chip")
                             for t in EXAMPLES]
                with gr.Row(elem_id="it-composer"):
                    question = gr.Textbox(
                        placeholder="Ask Guide අයියා, e.g. Is Adam's Peak hard to climb?",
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

        io = {
            "fn": respond,
            "inputs": [question, chatbot, province],
            "outputs": [question, chatbot, sources_panel],
        }
        province.change(scene_html, inputs=province, outputs=scene,
                        show_progress="hidden")
        send.click(**io)
        question.submit(**io)
        for chip, text in zip(chips, EXAMPLES, strict=True):
            chip.click(_fill(text), outputs=question).then(**io)
        clear.click(clear_all, outputs=[question, chatbot, sources_panel])
        chatbot.clear(clear_all, outputs=[question, chatbot, sources_panel])

    return demo


if __name__ == "__main__":
    build_app().launch(server_name="127.0.0.1", server_port=7860)
