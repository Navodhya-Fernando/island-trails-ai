"""Local, default-on observability. Never record prompts, credentials or raw provider bodies."""
from __future__ import annotations

import json
import logging
import time
import traceback
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from uuid import uuid4

from prometheus_client import Counter, Gauge, Histogram, start_http_server

ROOT = Path(__file__).resolve().parents[1]
REQUEST_ID: ContextVar[str] = ContextVar("request_id", default="")
HTTP = Counter("island_http_requests", "Completed API requests", ["endpoint", "status"])
LATENCY = Histogram("island_http_duration_seconds", "API latency", ["endpoint"])
STAGES = Histogram("island_stage_duration_seconds", "Pipeline stage latency", ["stage", "outcome"])
LAST_STAGE = Gauge("island_stage_last_seconds", "Last observed stage latency", ["stage"])
STAGE_COUNT = Counter("island_stage_observations", "Stage observations", ["stage"])
OUTCOMES = Counter("island_answer_outcomes", "Answer outcomes", ["outcome"])
FAILURES = Counter("island_failures", "Pipeline failure reasons", ["reason"])
LLM = Counter("island_llm_calls", "Logical model calls", ["operation", "outcome"])
TOKENS = Counter("island_llm_tokens", "Reported model token usage", ["operation", "kind"])
QUOTA = Gauge("island_groq_quota", "Last provider-reported quota values", ["kind"])
QUOTA_UPDATED = Gauge("island_groq_quota_updated_seconds", "Quota observation timestamp", ["kind"])
READY = Gauge("island_search_ready", "Search engine successfully loaded")
LOG = logging.getLogger("island_trails.telemetry")
LOG.propagate = False
STARTUP_LOG = logging.getLogger("uvicorn.error")

_HEADERS = {
    "x-ratelimit-limit-requests": "request_limit",
    "x-ratelimit-remaining-requests": "requests_remaining",
    "x-ratelimit-limit-tokens": "token_limit",
    "x-ratelimit-remaining-tokens": "tokens_remaining",
    "x-ratelimit-reset-requests": "request_reset_seconds",
    "x-ratelimit-reset-tokens": "token_reset_seconds",
    "retry-after": "retry_after_seconds",
}
for _kind in _HEADERS.values():
    QUOTA.labels(_kind).set(float("nan"))
    QUOTA_UPDATED.labels(_kind).set(0)


def event(name: str, **fields) -> None:
    """Call only with safe, explicitly selected fields, never arbitrary request content."""
    payload = {
        "time": datetime.now(UTC).isoformat(),
        "request_id": REQUEST_ID.get(),
        "event": name,
        **fields,
    }
    LOG.info(json.dumps(payload, ensure_ascii=False, default=str, allow_nan=False))


def failure(reason: str, **fields) -> None:
    FAILURES.labels(reason).inc()
    event("failure", reason=reason, **fields)


def exception_fields(exc: Exception) -> dict:
    """Stack locations and exception class, without potentially sensitive messages."""
    return {
        "exception_type": type(exc).__name__,
        "frames": [
            {"file": Path(f.filename).name, "line": f.lineno, "function": f.name}
            for f in traceback.extract_tb(exc.__traceback__)[-12:]
        ],
    }


@contextmanager
def stage(name: str):
    started = time.perf_counter()
    outcome = "ok"
    try:
        yield
    except Exception as exc:
        outcome = "error"
        event("stage_error", stage=name, **exception_fields(exc))
        raise
    finally:
        elapsed = time.perf_counter() - started
        STAGES.labels(name, outcome).observe(elapsed)
        LAST_STAGE.labels(name).set(elapsed)
        STAGE_COUNT.labels(name).inc()
        event("stage", stage=name, outcome=outcome, duration_ms=round(elapsed * 1000, 2))


def hits_event(name: str, hits: list[dict]) -> None:
    event(name, count=len(hits), hits=[
        {"chunk_id": h.get("chunk_id"), "place_id": h.get("place_id"),
         "score": str(h.get("score")), "rank": h.get("rank")}
        for h in hits
    ])


def duration_value(value: str) -> float:
    """Groq reset headers may use values such as 2m59s or 7.5s."""
    import re

    try:
        return float(value)
    except ValueError:
        pass
    parts = re.findall(r"(\d+(?:\.\d+)?)(ms|h|m|s)", value)
    if not parts or "".join(n + unit for n, unit in parts) != value:
        raise ValueError("Invalid duration")
    factors = {"h": 3600, "m": 60, "s": 1, "ms": 0.001}
    return sum(float(n) * factors[unit] for n, unit in parts)


def observe_quota(headers) -> None:
    observed = {}
    for header, kind in _HEADERS.items():
        value = headers.get(header)
        if value is None:
            continue
        try:
            parsed = duration_value(value)
            if not 0 <= parsed < float("inf"):
                continue
        except (ValueError, TypeError):
            continue
        QUOTA.labels(kind).set(parsed)
        QUOTA_UPDATED.labels(kind).set(time.time())
        observed[kind] = parsed
    if observed:
        event("quota", **observed)


def groq_completion(client, operation: str, **kwargs):
    """Capture raw response headers and usage; do not change SDK retry policy."""
    with stage("llm_" + operation):
        try:
            raw = client.chat.completions.with_raw_response.create(**kwargs)
            observe_quota(raw.headers)
            response = raw.parse()
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            http_response = getattr(exc, "response", None)
            if http_response is not None:
                observe_quota(http_response.headers)
            outcome = (
                "rate_limit" if status == 429 else
                "auth" if status in (401, 403) else
                "timeout" if "timeout" in type(exc).__name__.lower() else
                "provider_error"
            )
            LLM.labels(operation, outcome).inc()
            failure("LLM_" + outcome.upper(), operation=operation, status=status,
                    **exception_fields(exc))
            raise
        usage = getattr(response, "usage", None)
        for kind, attribute in (("input", "prompt_tokens"), ("output", "completion_tokens")):
            count = getattr(usage, attribute, None)
            if count is not None:
                TOKENS.labels(operation, kind).inc(count)
        LLM.labels(operation, "ok").inc()
        event("llm_response", operation=operation, model=kwargs.get("model"),
              input_tokens=getattr(usage, "prompt_tokens", None),
              output_tokens=getattr(usage, "completion_tokens", None))
        return response


def answer_outcome(response) -> None:
    tools = {t.name for t in response.tool_calls}
    if response.refused:
        outcome = "refused"
    elif "extractive_backup" in tools:
        outcome = "extractive"
    elif response.route:
        outcome = "route"
    elif tools & {"ask_starting_point", "find_location"}:
        outcome = "clarification"
    else:
        outcome = "generated"
    OUTCOMES.labels(outcome).inc()
    event("answer_outcome", outcome=outcome, source_ids=[s.chunk_id for s in response.sources],
          latency_ms=response.latency_ms, fallback="extractive_backup" in tools)


def install_middleware(app) -> None:
    @app.middleware("http")
    async def observe(request, call_next):
        token = REQUEST_ID.set(uuid4().hex)
        started = time.perf_counter()
        endpoint = request.url.path
        if endpoint not in {"/ask", "/search", "/route", "/health"}:
            endpoint = "other"
        status = 500
        event("request_start", endpoint=endpoint, method=request.method)
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = REQUEST_ID.get()
            return response
        except Exception as exc:
            failure("INTERNAL_ERROR", **exception_fields(exc))
            raise
        finally:
            elapsed = time.perf_counter() - started
            HTTP.labels(endpoint, str(status)).inc()
            LATENCY.labels(endpoint).observe(elapsed)
            event("request_end", endpoint=endpoint, status=status, duration_ms=round(elapsed * 1000, 2))
            REQUEST_ID.reset(token)


@contextmanager
def local_exporter(*, enabled: bool = True, port: int = 9464):
    """Start loopback-only telemetry for the API lifespan, unless disabled."""
    if not enabled:
        yield
        return

    try:
        server, _thread = start_http_server(port, addr="127.0.0.1")
    except OSError as exc:
        # A stale process or another worker may own the port. Keep serving the API,
        # but don't open a second rotating log writer in that process.
        STARTUP_LOG.warning(
            "Telemetry exporter cannot bind 127.0.0.1:%s (%s, errno=%s); "
            "API will continue without local telemetry.",
            port, type(exc).__name__, exc.errno,
        )
        yield
        return

    handler = None
    previous_level = LOG.level
    try:
        STARTUP_LOG.info("Telemetry exporter listening on http://127.0.0.1:%s/metrics", port)
        try:
            folder = ROOT / "logs"
            folder.mkdir(mode=0o700, exist_ok=True)
            handler = RotatingFileHandler(
                folder / "telemetry.jsonl", maxBytes=5_000_000, backupCount=4, encoding="utf-8",
            )
        except OSError as exc:
            STARTUP_LOG.warning(
                "Telemetry log unavailable (%s, errno=%s); metrics remain available.",
                type(exc).__name__, exc.errno,
            )
        else:
            handler.setFormatter(logging.Formatter("%(message)s"))
            LOG.addHandler(handler)
            LOG.setLevel(logging.INFO)
            event("exporter_started")

        yield
    finally:
        try:
            server.shutdown()
        finally:
            try:
                server.server_close()
            finally:
                if handler is not None:
                    LOG.removeHandler(handler)
                    handler.close()
                LOG.setLevel(previous_level)
