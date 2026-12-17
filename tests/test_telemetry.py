"""Offline tests for telemetry helpers."""
import errno
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
from fastapi.testclient import TestClient

import app.main as api
from app import telemetry as t
from app.config import Settings


def test_duration_headers():
    assert t.duration_value("2m59s") == 179
    assert t.duration_value("7.5s") == 7.5
    assert t.duration_value("150ms") == 0.15


def test_quota_observations():
    t.observe_quota({"x-ratelimit-remaining-requests": "17", "x-ratelimit-reset-tokens": "2.5s"})
    assert t.QUOTA.labels("requests_remaining")._value.get() == 17
    assert t.QUOTA.labels("token_reset_seconds")._value.get() == 2.5
    assert t.QUOTA_UPDATED.labels("requests_remaining")._value.get() > 0


def test_raw_completion_captures_usage():
    response = SimpleNamespace(usage=SimpleNamespace(prompt_tokens=11, completion_tokens=7))
    raw = SimpleNamespace(headers={"x-ratelimit-remaining-tokens": "500"}, parse=lambda: response)
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        with_raw_response=SimpleNamespace(create=lambda **kwargs: raw))))
    assert t.groq_completion(client, "generate", model="test") is response
    assert t.QUOTA.labels("tokens_remaining")._value.get() == 500


def _configure_api(monkeypatch, tmp_path, **overrides):
    monkeypatch.delenv("OBSERVABILITY_ENABLED", raising=False)
    monkeypatch.delenv("OBSERVABILITY_PORT", raising=False)
    settings = Settings(_env_file=None, **overrides)
    monkeypatch.setattr(api, "settings", settings)
    monkeypatch.setattr(api, "indexes_ready", lambda: False)
    monkeypatch.setattr(t, "ROOT", tmp_path)
    return settings


def test_exporter_settings_are_default_on_and_env_can_override(monkeypatch, tmp_path):
    monkeypatch.delenv("OBSERVABILITY_ENABLED", raising=False)
    monkeypatch.delenv("OBSERVABILITY_PORT", raising=False)
    settings = Settings(_env_file=None)
    assert settings.observability_enabled is True
    assert settings.observability_port == 9464

    env_file = tmp_path / ".env"
    env_file.write_text("OBSERVABILITY_ENABLED=0\nOBSERVABILITY_PORT=9465\n", encoding="utf-8")
    settings = Settings(_env_file=env_file)
    assert settings.observability_enabled is False
    assert settings.observability_port == 9465
    monkeypatch.setenv("OBSERVABILITY_ENABLED", "1")
    assert Settings(_env_file=env_file).observability_enabled is True


def test_api_startup_automatically_serves_metrics_and_shutdown_closes_server(monkeypatch, tmp_path):
    settings = _configure_api(monkeypatch, tmp_path)
    assert settings.observability_enabled is True

    started = []
    real_start = t.start_http_server

    def start_ephemeral(port, addr):
        # Check the production defaults, but use a free port for a real HTTP test.
        assert port == 9464
        assert addr == "127.0.0.1"
        server, thread = real_start(0, addr=addr)
        started.append(server)
        return server, thread

    monkeypatch.setattr(t, "start_http_server", start_ephemeral)
    previous_handlers = list(t.LOG.handlers)
    previous_level = t.LOG.level
    with TestClient(api.app) as client:
        assert client.get("/health").status_code == 200
        assert len(started) == 1
        response = httpx.get(
            f"http://127.0.0.1:{started[0].server_port}/metrics",
            timeout=3,
            trust_env=False,
        )
        assert response.status_code == 200
        assert "island_search_ready" in response.text
        assert "island_http_requests_total" in response.text
        assert "exporter_started" in (tmp_path / "logs" / "telemetry.jsonl").read_text(encoding="utf-8")

    assert started[0].socket.fileno() == -1
    assert t.LOG.handlers == previous_handlers
    assert t.LOG.level == previous_level


def test_exporter_can_be_disabled(monkeypatch, tmp_path):
    _configure_api(monkeypatch, tmp_path, observability_enabled=False)
    start = Mock()
    monkeypatch.setattr(t, "start_http_server", start)
    with TestClient(api.app) as client:
        assert client.get("/health").status_code == 200
    start.assert_not_called()
    assert not (tmp_path / "logs").exists()


def test_busy_exporter_port_does_not_prevent_api_startup(monkeypatch, tmp_path, caplog):
    _configure_api(monkeypatch, tmp_path)
    start = Mock(side_effect=OSError(errno.EADDRINUSE, "address in use"))
    monkeypatch.setattr(t, "start_http_server", start)
    with TestClient(api.app) as client:
        assert client.get("/health").status_code == 200
    start.assert_called_once_with(9464, addr="127.0.0.1")
    assert "API will continue without local telemetry" in caplog.text
    assert not (tmp_path / "logs").exists()


def test_unwritable_log_directory_keeps_metrics_running(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(t, "ROOT", tmp_path)
    server = Mock()
    start = Mock(return_value=(server, Mock()))
    monkeypatch.setattr(t, "start_http_server", start)
    monkeypatch.setattr(t, "RotatingFileHandler", Mock(side_effect=PermissionError(errno.EACCES, "denied")))
    with t.local_exporter(port=9465):
        start.assert_called_once_with(9465, addr="127.0.0.1")
        server.shutdown.assert_not_called()
    server.shutdown.assert_called_once()
    server.server_close.assert_called_once()
    assert "metrics remain available" in caplog.text
