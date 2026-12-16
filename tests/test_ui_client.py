"""Tests for ui/api_client.py (no Gradio and no running server needed)."""

import httpx

from app.schemas import AskRequest
from ui import api_client


def test_without_api_url_the_mock_is_used(monkeypatch):
    monkeypatch.delenv("API_URL", raising=False)
    assert api_client.using_mock()
    body = api_client.ask_backend(AskRequest(question="Tell me about Sigiriya"))
    assert body["sources"][0]["chunk_id"].startswith("mock-")


def test_use_mock_api_wins_over_api_url(monkeypatch):
    monkeypatch.setenv("API_URL", "http://localhost:8000")
    monkeypatch.setenv("USE_MOCK_API", "1")
    assert api_client.using_mock()


def test_real_backend_is_called(monkeypatch):
    monkeypatch.setenv("API_URL", "http://backend.test/")
    monkeypatch.delenv("USE_MOCK_API", raising=False)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"answer": "Yes [1]", "refused": False, "sources": [
            {"n": 1, "chunk_id": "c1", "place_name": "Sigiriya", "title": "Sigiriya", "section": "Intro",
             "source_url": "https://en.wikipedia.org/wiki/Sigiriya", "date_downloaded": "2026-12-14"}],
            "tool_calls": [], "latency_ms": 12})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        body = api_client.ask_backend(AskRequest(question="Sigiriya?"), client=client)
    assert seen["url"] == "http://backend.test/ask"
    assert body["answer"] == "Yes [1]"


def test_unreachable_backend_gives_a_readable_message(monkeypatch):
    monkeypatch.setenv("API_URL", "http://backend.test")
    monkeypatch.delenv("USE_MOCK_API", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        body = api_client.ask_backend(AskRequest(question="Sigiriya?"), client=client)
    assert body["refused"] is True
    assert "trouble connecting" in body["answer"]

def test_backend_timeout(monkeypatch):
    monkeypatch.setenv("API_URL", "http://backend.test")
    monkeypatch.delenv("USE_MOCK_API", raising=False)

    def handler(request):
        raise httpx.ReadTimeout("timeout", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        body = api_client.ask_backend(
            AskRequest(question="Sigiriya?"), client=client
        )

    assert body["ui_error"] is True
    assert "longer than expected" in body["answer"]


def test_backend_busy(monkeypatch):
    monkeypatch.setenv("API_URL", "http://backend.test")
    monkeypatch.delenv("USE_MOCK_API", raising=False)

    for status in (429, 503):
        def handler(request, status=status):
            return httpx.Response(status)

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            body = api_client.ask_backend(
                AskRequest(question="Sigiriya?"), client=client
            )

        assert body["ui_error"] is True
        assert "temporarily busy" in body["answer"]


def test_backend_server_error(monkeypatch):
    monkeypatch.setenv("API_URL", "http://backend.test")
    monkeypatch.delenv("USE_MOCK_API", raising=False)

    def handler(request):
        return httpx.Response(500)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        body = api_client.ask_backend(
            AskRequest(question="Sigiriya?"), client=client
        )

    assert body["ui_error"] is True
    assert "temporary problem" in body["answer"]


def test_invalid_json_response(monkeypatch):
    monkeypatch.setenv("API_URL", "http://backend.test")
    monkeypatch.delenv("USE_MOCK_API", raising=False)

    def handler(request):
        return httpx.Response(200, text="Invalid JSON")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        body = api_client.ask_backend(
            AskRequest(question="Sigiriya?"), client=client
        )

    assert body["ui_error"] is True
    assert "couldn\'t complete your answer" in body["answer"]


def test_invalid_response_structure(monkeypatch):
    monkeypatch.setenv("API_URL", "http://backend.test")
    monkeypatch.delenv("USE_MOCK_API", raising=False)

    def handler(request):
        return httpx.Response(200, json={"invalid": "data"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        body = api_client.ask_backend(
            AskRequest(question="Sigiriya?"), client=client
        )

    assert body["ui_error"] is True
    assert "couldn\'t complete your answer" in body["answer"]
