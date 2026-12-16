"""Rewrite follow-up questions into standalone questions using Groq."""

import logging

from groq import APIError

from app.config import get_settings
from app.llm.client import get_groq_client
from app.llm.prompts import (
    REWRITE_SYSTEM_PROMPT,
    build_rewrite_prompt,
)
from app.schemas import ChatTurn


def _rewrite_with_groq(
    question: str,
    history: list[ChatTurn],
) -> str:
    """Rewrite a follow-up question using Groq."""
    settings = get_settings()
    client = get_groq_client()

    user_prompt = build_rewrite_prompt(question, history)

    try:
        response = client.chat.completions.create(
            model=settings.groq_model,
            messages=[
                {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            max_completion_tokens=256,
        )
    except APIError as exc:
        raise RuntimeError(f"Groq API request failed: {exc}") from exc

    rewritten_question = response.choices[0].message.content

    if not rewritten_question:
        raise RuntimeError("Groq returned an empty response.")

    return rewritten_question.strip()


def rewrite_question(
    question: str,
    history: list[ChatTurn] | None = None,
) -> str:
    """Rewrite a follow-up question using conversation history."""
    if not question.strip():
        return question

    if not history:
        return question

    try:
        rewritten_question = _rewrite_with_groq(question, history)
    except RuntimeError as exc:
        logging.getLogger(__name__).warning("rewrite_failed exception_type=%s", type(exc).__name__)
        return question

    return rewritten_question or question
