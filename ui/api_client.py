"""How the UI talks to the backend.

Set API_URL (for example in .env: API_URL=http://127.0.0.1:8010) to use the real
FastAPI backend (app/main.py). Without API_URL, or with USE_MOCK_API=1, the UI uses
the mock in ui/mock_api.py, so the screen can be worked on without the backend.
"""

from __future__ import annotations

import logging
import os

import httpx
from pydantic import ValidationError

from app.schemas import AskRequest, AskResponse
from ui.messages import ERROR_MESSAGES
from ui.mock_api import mock_ask

log = logging.getLogger("island_trails.ui")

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
        code = "timeout"
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        code = "busy" if status in (429, 503) else "server" if status >= 500 else "request"
    except httpx.HTTPError:
        code = "connection"
    except (ValidationError, ValueError):
        code = "invalid_response"

    return error_response(code)


def error_response(code: str) -> dict:
    """Return safe public copy; never include response bodies or exception details."""
    code = code if code in ERROR_MESSAGES else "unexpected"
    log.warning("ui_request_failed code=%s", code)
    result = AskResponse(answer=ERROR_MESSAGES[code], refused=True).model_dump(mode="json")
    result.update(ui_error=True, ui_error_code=code)
    return result
