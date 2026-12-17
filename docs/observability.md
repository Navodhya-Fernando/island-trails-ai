# Local developer observability (AI-assisted implementation)

This branch depends on PR #28. Keep the Gradio chatbot on port 7860 unchanged. The developer console is a separate dependency-free Node.js server, authenticated with HTTP Basic on loopback. Grafana has its own login. All services bind to loopback; Docker Compose uses Linux host networking. Do not expose these ports publicly. This setup is for the developer's Linux laptop, not production or Windows/Mac without adaptation.

## Start

From the repository root, install Python dependencies and create a log directory:

```bash
python -m pip install -r requirements.txt
mkdir -p logs
cp observability/.env.example observability/.env
```

Set a strong unique GRAFANA_ADMIN_PASSWORD in observability/.env (ignored by Git). Start Docker:

```bash
docker compose --env-file observability/.env -f observability/compose.yaml up -d
```

Start FastAPI in a separate terminal, using a single worker:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

The metrics exporter automatically starts with the FastAPI lifespan on
`127.0.0.1:9464`. No enable command is required. Set `OBSERVABILITY_ENABLED=0`
in the root `.env` or in the process environment to disable the exporter and
its structured log writer. `OBSERVABILITY_PORT` can override the port if the
Prometheus scrape target is updated to match. Process environment variables take
precedence over the root `.env` file.

Use a single API worker; `--reload` is supported for local development. The
startup log reports the exporter URL. If the port is already occupied, the API
continues without running a duplicate exporter or rotating log writer, and logs
a warning. If the log directory is unwritable, metrics still run without
structured logs. Stop the old API process before restarting to avoid stale
metrics. Grafana, Prometheus and the optional Node console still need to be
started separately.

Start the existing chatbot as usual:

```bash
python -m ui.app
```

In another terminal start the console (Node.js 20+):

```bash
read -rs -p "Developer console password: " DEV_CONSOLE_PASSWORD; echo
export DEV_CONSOLE_PASSWORD
npm --prefix developer-console start
```

Open http://127.0.0.1:3001 (admin / your console password) or http://127.0.0.1:3000/d/island-overview (admin / Grafana password). Prometheus is http://127.0.0.1:9090; exporter http://127.0.0.1:9464/metrics. Both are local only.

## Verify

Run Ruff and pytest, validate Compose config and inspect service logs. Ask chatbot questions then use the request explorer. Each request has a server-generated X-Request-ID and stage events. Quota only updates after a provider response containing the relevant headers; NaN/unknown is deliberate. Calls count logical SDK calls, not hidden retry attempts. Quota reflects the configured model/account's last reported allowance, not a cloud dashboard balance. Provider failure status, exception class and stack frame locations are collected; arbitrary exception messages, prompts, raw responses, location text and credentials are excluded. Logs rotate at 5 MB with four backups; Loki and Prometheus retain seven days. No full OpenTelemetry/Tempo integration or benchmark runner in this first pass.

```bash
python -m ruff check .
python -m pytest -v
docker compose --env-file observability/.env -f observability/compose.yaml config --quiet
curl -fsS http://127.0.0.1:9464/metrics | grep island_
```

Stop stack with docker compose --env-file observability/.env -f observability/compose.yaml down (volumes preserved). Do not use down -v unless you intend to delete telemetry history.

## Limitations

AI-assisted code, not executed against Docker or live Groq in this environment. Review and run local tests before merging. Existing UI error-handling PR #27 is separate; public tools-used panel remains unchanged. Single-process telemetry only; request IDs in structured logs, not Prometheus labels. No public developer navigation. Logs are selected diagnostic events rather than indiscriminate raw application logs.

## V2 dashboard

Latest observed stage durations complement p95 when traffic is sparse. Quota values are provider snapshots, not a guaranteed current balance. Dashboard timestamps are displayed in browser-local time. Benchmark runs are initiated manually from the authenticated console; they send repository test questions to the real API, sequentially, and persist results under logs/benchmarks. Automatic checks measure response format, expected source coverage and refusal behaviour, not factual correctness. Review answer text manually. No provider switching, distributed tracing or host/container monitoring is included in V2.

V2 benchmark start is a POST from the authenticated local browser only. Select a small sample first; a follow-up automatically includes its parent. Runs are sequential with a 1.5 second interval, stop after an API error or (by default) extractive fallback, and can be stopped between requests. A full 23-question run can use up to 26 logical inference calls before retries. No hard quota guarantee; other clients and SDK retries may consume allowance. The run records answers, source coverage, structural citation checks, refusal and fallback, and request IDs; manual factual review is still required. Run `npm --prefix developer-console test` for offline Node tests. Benchmark logs are local and git-ignored.
