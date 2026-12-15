"""Groq API client configuration."""

from functools import lru_cache

from groq import Groq

from app.config import get_settings


@lru_cache(maxsize=1)
def get_groq_client() -> Groq:
    """Return a reusable Groq client."""
    settings = get_settings()

    if not settings.groq_api_key.strip():
        raise RuntimeError(
            "GROQ_API_KEY is missing. Configure it in your local .env file."
        )

    return Groq(api_key=settings.groq_api_key)
