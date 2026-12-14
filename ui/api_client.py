"""How the UI talks to the backend.

Set API_URL (for example in .env: API_URL=http://localhost:8000) to use the real
FastAPI backend (app/main.py). Without API_URL, or with USE_MOCK_API=1, the UI uses
the mock in ui/mock_api.py, so the screen can be worked on without the backend.
"""

from __future__ import annotations

import os

import httpx

from app.schemas import AskRequest, AskResponse
from ui.mock_api import mock_ask

TIMEOUT_SECONDS = 120   # the first question loads the search models, which takes a while


def api_url() -> str | None:
    if os.getenv("USE_MOCK_API", "").strip().lower() in {"1", "true", "yes"}:
        return None
    url = os.getenv("API_URL", "").strip().rstrip("/")
    return url or None


def using_mock() -> bool:
    return api_url() is None


def ask_backend(request: AskRequest, client: httpx.Client | None = None) -> dict:
    """Send the question to the backend and return the AskResponse as a dict."""
    url = api_url()
    if url is None:
        return mock_ask(request)
    try:
        if client is None:
            with httpx.Client(timeout=TIMEOUT_SECONDS) as own:
                resp = own.post(f"{url}/ask", json=request.model_dump(mode="json"))
        else:
            resp = client.post(f"{url}/ask", json=request.model_dump(mode="json"))
        resp.raise_for_status()
        return AskResponse.model_validate(resp.json()).model_dump(mode="json")
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text[:300]
        message = f"The backend answered with an error ({exc.response.status_code}): {detail}"
    except httpx.HTTPError as exc:
        message = f"The backend at {url} could not be reached ({type(exc).__name__}). Is it running?"
    return AskResponse(answer=message, refused=True).model_dump(mode="json")
