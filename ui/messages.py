"""Tourist-facing copy and response states; never change the API evaluation contract."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.route import load_places
from app.schemas import REFUSAL

LEGACY_REFUSED_PREFIX = "**Not in my documents.** "
LEGACY_ERROR_PREFIX = "**Service error.** "
EXCERPT_PREFIX = (
    "I found some related information in my travel sources. "
    "These excerpts may not fully answer your question.\n\n"
)
ESTIMATE_PREFIX = (
    "I can offer a rough route estimate, but I couldn't obtain road directions. "
    "Please check a navigation service before travelling.\n\n"
)
REFUSAL_TEXT = (
    "I couldn't find enough reliable information to answer that confidently. "
    "Try asking about a specific Sri Lankan attraction, its history or how to get there."
)
FALLBACK_REFUSAL = (
    "I couldn't complete a reliable answer this time. "
    "Please try again in a moment, or ask about a specific attraction."
)
ERROR_MESSAGES = {
    "timeout": "This is taking longer than expected. Your question is ready to retry.",
    "busy": "I'm temporarily busy. Please try again in a moment.",
    "server": "I'm having a temporary problem preparing your answer. Please try again.",
    "request": "I couldn't process that request. Try a shorter or more specific question.",
    "connection": "I'm having trouble connecting right now. Please try again.",
    "invalid_response": "I couldn't complete your answer this time. Please try again.",
    "unexpected": "I couldn't complete your request right now. Please try again.",
}
SOCIAL_MESSAGES = {
    "greeting": "Ayubowan! I'm Guide Aiya, your Sri Lankan travel companion. "
                "Where would you like to explore?",
    "thanks": "You're welcome! I'm here if you have another travel question.",
    "goodbye": "Safe travels! Feel free to come back whenever you're planning your next adventure.",
    "help": "I can help you explore Sri Lankan attractions, learn about their history "
            "and plan driving routes between supported locations. "
            "I use a collection of travel sources, so I may not have current prices, "
            "opening hours or every local detail. What would you like to explore?",
}
_SOCIAL_INPUTS = {
    "hi": "greeting", "hello": "greeting", "hey": "greeting",
    "good morning": "greeting", "good evening": "greeting", "ayubowan": "greeting",
    "ආයුබෝවන්": "greeting", "வணக்கம்": "greeting",
    "thanks": "thanks", "thank you": "thanks", "thanks a lot": "thanks",
    "bye": "goodbye", "goodbye": "goodbye", "see you": "goodbye",
    "help": "help", "what can you do": "help", "how can you help me": "help",
    "who are you": "help", "what can i ask you": "help",
}
SOURCE_MESSAGES = {
    "idle": "After you ask a question, references for factual travel answers will appear here.",
    "searching": "Looking for relevant travel information...",
    "unavailable": "No sources were cited because there was not enough evidence to answer.",
    "error": "No sources are available for this request. Please try again.",
    "route": "See the map for the suggested driving route. Travel times are estimates.",
    "estimate": "The map shows connections between stops, not actual road directions.",
    "clarify": "I'll look for a route once I know your starting point.",
    "social": "References will appear when you ask a factual travel question.",
    "info": "No document references are needed for this response.",
}
GUIDE_MESSAGES = {
    "idle": ("waving", "Where shall we explore today?"),
    "searching": ("phone", "Looking up your question..."),
    "answer": ("pointing", "You can explore the references on the right."),
    "unavailable": ("phone", "We can try a more specific travel question."),
    "error": ("phone", "Please try again when you're ready."),
    "route": ("pointing", "Explore the stops on your map."),
    "estimate": ("pointing", "This is a rough estimate, so check the roads before travelling."),
    "clarify": ("waving", "A nearby town is a great starting point."),
    "social": ("waving", "Ready when you are!"),
    "info": ("waving", "What would you like to explore next?"),
}


@dataclass(frozen=True)
class Presentation:
    state: str
    answer: str


def social_reply(question: str) -> str | None:
    """Only exact conversational phrases; never intercept a substantive question."""
    normalized = " ".join(question.casefold().strip().rstrip("!?.,").split())
    key = _SOCIAL_INPUTS.get(normalized)
    return SOCIAL_MESSAGES.get(key) if key else None


def refusal_message(question: str) -> str:
    """Personalize only using an exact known attraction name, not guessed entities."""
    # Use the existing local metadata; no provider calls or arbitrary question echo.
    names = {
        stop.place_name for stop in load_places().values()
        if re.search(r"(?<!\w)" + re.escape(stop.place_name) + r"(?!\w)", question, re.IGNORECASE)
    }
    if len(names) == 1:
        name = next(iter(names))
        return (
            f"I couldn't verify the information you're asking for about {name}. "
            "You can try asking about its history, location or how to get there."
        )
    return REFUSAL_TEXT


def present(question: str, response: dict) -> Presentation:
    """Decide how to present a validated response without altering its factual claims."""
    tools = {t.get("name") for t in response.get("tool_calls", [])}
    if response.get("ui_error"):
        return Presentation("error", ERROR_MESSAGES.get(
            response.get("ui_error_code"), ERROR_MESSAGES["unexpected"]
        ))
    if response.get("refused"):
        if "extractive_backup" in tools:
            return Presentation("error", FALLBACK_REFUSAL)
        return Presentation("unavailable", refusal_message(question))
    answer = response["answer"]
    route = response.get("route")
    if route:
        answer = answer.replace("Here's the best driving order:", "Here's a suggested driving route:", 1)
        if route.get("method") == "estimate":
            return Presentation("estimate", ESTIMATE_PREFIX + answer)
        return Presentation("route", answer)
    if "ask_starting_point" in tools or "find_location" in tools:
        return Presentation("clarify", answer)
    if "extractive_backup" in tools:
        answer = EXCERPT_PREFIX + answer
    return Presentation("answer" if response.get("sources") else "info", answer)


def is_error_message(content: str) -> bool:
    return (
        content.startswith(LEGACY_ERROR_PREFIX)
        or content in ERROR_MESSAGES.values()
        or content == FALLBACK_REFUSAL
    )


def canonical_answer(content: str, question: str) -> str:
    """Preserve refusal and route-follow-up contracts in the model's chat history."""
    if content.startswith(LEGACY_REFUSED_PREFIX) or content in (
        REFUSAL_TEXT, refusal_message(question),
    ):
        return REFUSAL
    return content.removeprefix(EXCERPT_PREFIX).removeprefix(ESTIMATE_PREFIX)
