
"""Gradio frontend for the Island Trails Travel Assistant."""

from pathlib import Path

import gradio as gr

from app.schemas import PROVINCES, AskRequest
from ui.api_client import api_url, ask_backend, using_mock

try:  # read API_URL / USE_MOCK_API from .env when python-dotenv is installed
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None
if load_dotenv is not None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def create_theme() -> gr.themes.Base:
    """Create the Island Trails visual theme."""

    return gr.themes.Soft(
        primary_hue="emerald",
        secondary_hue="teal",
        neutral_hue="slate",
        font=["Inter", "Arial", "sans-serif"],
        radius_size="lg",
        spacing_size="md",
    )




def format_sources(sources: list[dict]) -> str:
    """Convert source records into readable Markdown."""

    if not sources:
        return "No supporting sources available."

    sections = []

    for source in sources:
        sections.append(
            f"### [{source['n']}] {source['title']}\n"
            f"**Place:** {source['place_name']}\n\n"
            f"**Section:** {source['section']}\n\n"
            f"[View source]({source['source_url']})"
        )

    return "\n\n---\n\n".join(sections)


def format_tool_calls(tool_calls: list[dict]) -> str:
    """Convert tool-call records into readable Markdown."""

    if not tool_calls:
        return "No tool calls were made."

    sections = []

    for tool in tool_calls:
        sections.append(
            f"### {tool['name']}\n"
            f"**Arguments:** `{tool['arguments']}`\n\n"
            f"**Result:** {tool['result_summary']}"
        )

    return "\n\n---\n\n".join(sections)



def respond(
    question: str,
    history: list[dict],
    province: str,
) -> tuple:
    """Send a question to the backend (or the mock) and update the UI."""

    question = question.strip()
    history = history or []

    if not question:
        return "", history, gr.skip(), gr.skip()

    clean_history = [
        {
            "role": message["role"],
            "content": message["content"].removeprefix(
                "⚠️ **Information unavailable**\n\n"
            ) if message["role"] == "assistant"
            else message["content"],
        }
        for message in history
    ]

    request = AskRequest(
        question=question,
        history=clean_history,
        province=None if province == "All Provinces" else province,
    )

    response = ask_backend(request)

    answer = response["answer"]

    if response["refused"]:
        answer = (
            "⚠️ **Information unavailable**\n\n"
            f"{answer}"
        )

    updated_history = history + [
        {"role": "user", "content": question},
        {"role": "assistant", "content": answer},
    ]

    sources_text = format_sources(response["sources"])
    tool_calls_text = format_tool_calls(response["tool_calls"])

    return "", updated_history, sources_text, tool_calls_text


def build_app() -> gr.Blocks:
    """Create the Gradio chat interface."""

    css_path = Path(__file__).with_name("theme.css")

    with gr.Blocks(
        title="Island Trails",
        theme=create_theme(),
        css=css_path.read_text(encoding="utf-8"),
    ) as demo:
        gr.Markdown(
            "# Island Trails Travel Assistant\n\n"
            "Discover Sri Lanka with AI.",
            elem_id="app-header",
        )
        gr.Markdown(
            "**Mock mode — development preview**" if using_mock()
            else f"Connected to the backend at {api_url()}"
        )

        province = gr.Dropdown(
            choices=[("All Provinces", "All Provinces")] + [
                (name, code)
                for code, name in PROVINCES.items()
                if code != "GEN"
            ],
            value="All Provinces",
            label="Province",
        
        
        )

        with gr.Row():  
            with gr.Column(scale=3):
                chatbot = gr.Chatbot(
                    type="messages",
                    label="Island Trails Chat",
                    height=400,
                    allow_tags=False,
                    elem_id="travel-chatbot",
                )

            with gr.Column(
                scale=2,
                elem_id="sources-container",
            ):
                gr.Markdown("## Sources")

                sources_panel = gr.Markdown(
                    value="No supporting sources available."
                )

                with gr.Accordion("Tool Calls", open=False):
                    tool_calls_panel = gr.Markdown(
                        value="No tool calls were made."
                    )

        

        with gr.Row():
            question = gr.Textbox(
                placeholder="Ask about a tourist attraction...",
                label="Your question",
                scale=4,
            )

            send = gr.Button(
                "Send",
                variant="primary",
                scale=1,
                elem_id="send-button",
            )

        clear = gr.Button("Clear conversation")


        send.click(
            fn=respond,
            inputs=[question, chatbot, province],
            outputs=[
                question,
                chatbot,
                sources_panel,
                tool_calls_panel,
            ],
        )

        question.submit(
            fn=respond,
            inputs=[question, chatbot, province],
            outputs=[
                question,
                chatbot,
                sources_panel,
                tool_calls_panel,
            ],
        )


        
        clear.click(
            fn=lambda: (
                "",
                [],
                "No supporting sources available.",
                "No tool calls were made.",
            ),
            outputs=[
                question,
                chatbot,
                sources_panel,
                tool_calls_panel,
            ],
        )



        chatbot.clear(
            fn=lambda: (
                "",
                "No supporting sources available.",
                "No tool calls were made.",
            ),
            outputs=[
                question,
                sources_panel,
                tool_calls_panel,
            ],
        )



    return demo


if __name__ == "__main__":
    build_app().launch(
        server_name="127.0.0.1",
        server_port=7860,
    )
