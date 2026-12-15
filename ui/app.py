"""Gradio frontend for the Island Trails Travel Assistant.

Run:  python -m ui.app   (then open http://127.0.0.1:7860)
Photos: run `python -m ui.fetch_images` once to fill ui/assets/images.json.
"""

from __future__ import annotations

from pathlib import Path

import gradio as gr

from app.schemas import PROVINCES, AskRequest
from ui.api_client import ask_backend, using_mock
from ui.components import (
    ASSETS,
    credits_html,
    header_html,
    intro_html,
    load_images,
    slideshow_css,
    slideshow_html,
    sources_html,
    tool_calls_html,
)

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
    "How do I get to Nine Arches Bridge in Ella?",
    "What can I see at Galle Fort?",
    "When is the Esala Perahera in Kandy?",
]
CHAT_PLACEHOLDER = (
    "### Ayubowan! 🌴\n"
    "Ask about a place, a route or the best time to visit. "
    "Every answer lists the sources it used."
)
IMAGES = load_images()


def create_theme() -> gr.themes.Base:
    """Glass theme: transparent blocks over the photo backdrop (see theme.css)."""
    return gr.themes.Soft(
        primary_hue="teal",
        secondary_hue="amber",
        neutral_hue="slate",
        font=[gr.themes.GoogleFont("Plus Jakarta Sans"), "system-ui", "sans-serif"],
        radius_size="lg",
    ).set(
        body_background_fill="transparent",
        body_background_fill_dark="transparent",
        block_background_fill="transparent",
        block_background_fill_dark="transparent",
        body_text_color="#f1f5f4",
        body_text_color_dark="#f1f5f4",
    )


def province_choices() -> list[tuple[str, str]]:
    return [("All of Sri Lanka", ALL)] + [
        (name, code) for code, name in PROVINCES.items() if code != "GEN"
    ]


def _strip_prefix(message: dict) -> dict:
    content = message["content"]
    if message["role"] == "assistant" and isinstance(content, str):
        content = content.removeprefix(REFUSED_PREFIX)
    return {"role": message["role"], "content": content}


def respond(question: str, history: list[dict], province: str):
    """Show the question at once, then the answer, its sources and tool calls."""
    question = (question or "").strip()
    history = history or []
    if not question:
        yield "", history, gr.skip(), gr.skip()
        return

    pending = history + [{"role": "user", "content": question}]
    yield "", pending, gr.skip(), gr.skip()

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
    yield (
        "",
        final,
        sources_html(response["sources"], IMAGES["places"]),
        tool_calls_html(response["tool_calls"]),
    )


def clear_all():
    return "", [], sources_html([]), tool_calls_html([])


def _fill(text: str):
    return lambda: text


def build_app() -> gr.Blocks:
    css = Path(__file__).with_name("theme.css").read_text(encoding="utf-8")
    css += slideshow_css(len(IMAGES["hero"]))
    logo = ASSETS / "logo.svg"

    with gr.Blocks(
        title="Island Trails · Sri Lanka travel assistant",
        theme=create_theme(),
        css=css,
        head='<meta name="theme-color" content="#06181a">',
        fill_width=False,
    ) as demo:
        gr.HTML(slideshow_html(IMAGES["hero"]))
        gr.HTML(header_html(using_mock()))
        gr.HTML(intro_html())

        province = gr.Radio(
            choices=province_choices(),
            value=ALL,
            show_label=False,
            container=False,
            elem_id="it-provinces",
        )

        with gr.Row(elem_id="it-main", equal_height=True):
            with gr.Column(scale=3, elem_id="it-chat-panel"):
                chatbot = gr.Chatbot(
                    type="messages",
                    show_label=False,
                    height=470,
                    allow_tags=False,
                    elem_id="it-chat",
                    placeholder=CHAT_PLACEHOLDER,
                    avatar_images=(None, str(logo)) if logo.exists() else None,
                    show_copy_button=True,
                )
            with gr.Column(scale=2, elem_id="it-side-panel"):
                gr.HTML('<h3 class="it-side-title">Sources</h3>')
                sources_panel = gr.HTML(sources_html([]))
                with gr.Accordion("Tools used", open=False, elem_id="it-tools"):
                    tool_calls_panel = gr.HTML(tool_calls_html([]))

        with gr.Row(elem_id="it-chips"):
            chips = [
                gr.Button(text, size="sm", elem_classes="it-chip") for text in EXAMPLES
            ]

        with gr.Row(elem_id="it-composer", equal_height=True):
            question = gr.Textbox(
                placeholder="Ask about Sri Lanka… e.g. Is Adam's Peak hard to climb?",
                show_label=False,
                container=False,
                lines=1,
                max_lines=4,
                scale=8,
                autofocus=True,
            )
            send = gr.Button("➤", variant="primary", scale=0, elem_id="it-send")
            clear = gr.Button("Clear", scale=0, elem_id="it-clear")

        gr.HTML(credits_html(IMAGES["hero"]))

        io = {
            "fn": respond,
            "inputs": [question, chatbot, province],
            "outputs": [question, chatbot, sources_panel, tool_calls_panel],
        }
        send.click(**io)
        question.submit(**io)
        for chip, text in zip(chips, EXAMPLES, strict=True):
            chip.click(_fill(text), outputs=question).then(**io)
        clear.click(clear_all, outputs=[question, chatbot, sources_panel, tool_calls_panel])
        chatbot.clear(clear_all, outputs=[question, chatbot, sources_panel, tool_calls_panel])

    return demo


if __name__ == "__main__":
    build_app().launch(server_name="127.0.0.1", server_port=7860)
