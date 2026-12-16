"""Offline tests for telemetry helpers."""
from types import SimpleNamespace

from app import telemetry as t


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
