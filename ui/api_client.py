"""How the UI talks to the backend.

Set API_URL (for example in .env: API_URL=http://127.0.0.1:8010) to use the real
FastAPI backend (app/main.py). Without API_URL, or with USE_MOCK_API=1, the UI uses
the mock in ui/mock_api.py, so the screen can be worked on without the backend.
"""

from __future__ import annotations

import os

import httpx
from pydantic import ValidationError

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
    """Send the question to the backend and handle technical errors."""
    url = api_url()

    if url is None:
        return mock_ask(request)

    try:
        if client is None:
            with httpx.Client(timeout=TIMEOUT_SECONDS) as own:
                resp = own.post(
                    f"{url}/ask",
                    json=request.model_dump(mode="json"),
                )
        else:
            resp = client.post(
                f"{url}/ask",
                json=request.model_dump(mode="json"),
            )

        resp.raise_for_status()
        return AskResponse.model_validate(resp.json()).model_dump(mode="json")

    except httpx.TimeoutException:
        message = (
            "The request is taking longer than expected. "
            "Please try again."
        )

    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code

        if status in (429, 503):
            message = (
                "The service is currently busy. "
                "Please try again shortly."
            )
        elif status >= 500:
            message = (
                "The server is experiencing a temporary problem. "
                "Please try again later."
            )
        else:
            message = (
                "The server could not process your request. "
                "Please try again."
            )

    except httpx.HTTPError:
        message = (
            "The backend could not be reached. "
            "Please check your connection and try again."
        )

    except (ValidationError, ValueError):
        message = (
            "An unexpected response was received from the server. "
            "Please try again."
        )

    result = AskResponse(
        answer=message,
        refused=True,
    ).model_dump(mode="json")

    result["ui_error"] = True
    return result
