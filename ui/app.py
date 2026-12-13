
"""Gradio frontend for the Island Trails Travel Assistant."""

import gradio as gr

from app.schemas import PROVINCES, AskRequest
from ui.mock_api import mock_ask


def respond(
    question: str,
    history: list[dict],
    province: str,
) -> tuple[str, list[dict]]:
    """Send a question to the mock backend and update the chat."""

    question = question.strip()
    history = history or []

    if not question:
        return "", history

    request = AskRequest(
        question=question,
        history=history,
        province=None if province == "All Provinces" else province,
    )

    response = mock_ask(request)

    updated_history = history + [
        {"role": "user", "content": question},
        {"role": "assistant", "content": response["answer"]},
    ]

    return "", updated_history


def build_app() -> gr.Blocks:
    """Create the Gradio chat interface."""

    with gr.Blocks(title="Island Trails") as demo:
        gr.Markdown("# Island Trails Travel Assistant")
        gr.Markdown("Discover Sri Lanka with AI.")
        gr.Markdown("**Mock mode — development preview**")

        province = gr.Dropdown(
            choices=[("All Provinces", "All Provinces")] + [
                (name, code)
                for code, name in PROVINCES.items()
                if code != "GEN"
            ],
            value="All Provinces",
            label="Province",
        
        
        )

        chatbot = gr.Chatbot(
            type="messages",
            label="Island Trails Chat",
            height=400,
            allow_tags=False,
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
            )

        clear = gr.Button("Clear conversation")

        send.click(
            fn=respond,
            inputs=[question, chatbot, province],
            outputs=[question, chatbot],
        )

        question.submit(
            fn=respond,
            inputs=[question, chatbot, province],
            outputs=[question, chatbot],
        )

        clear.click(
            fn=lambda: ("", []),
            outputs=[question, chatbot],
        )

    return demo


if __name__ == "__main__":
    build_app().launch(
        server_name="127.0.0.1",
        server_port=7860,
    )
