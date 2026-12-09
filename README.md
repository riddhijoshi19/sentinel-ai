# Sentinel AI

Sentinel is a portfolio prototype for investigating software incidents. Submit a report such as “Payments are failing.” Sentinel uses read-only diagnostic tools to gather evidence, produces a grounded report, and lets you decide what to investigate next. It does not repair systems or open tickets.

## What happens when you click Submit?

1. The React dashboard sends `POST /api/v1/incidents/jobs` to FastAPI. The API returns HTTP 202 and a job ID; that is a receipt, not the result.
2. FastAPI starts a background task in the API process. The task loads tools from the custom FastMCP server, creates a LangGraph workflow, and runs it with the configured model.
3. The tools can read payment metrics from Prometheus, traces from Jaeger, logs from Loki, and recent changes from an optional configured GitHub repository. The demo payment service emits the telemetry; Sentinel investigates it.
4. The dashboard polls for the job. The workflow records evidence and verifies its report before the dashboard shows **Report ready**. **Run again** starts a separate investigation.

```mermaid
flowchart LR
  UI[React dashboard] --> API[FastAPI API]
  API --> JOB[In-process investigation job]
  JOB --> G[LangGraph workflow]
  G --> M[FastMCP tools]
  M --> OBS[Prometheus / Jaeger / Loki / optional GitHub]
  G --> R[Evidence-backed report]
  UI -. polls job .-> API
```

## Local demo

Requires Python 3.12, uv, Node.js, Docker, and a server-side model API key with access to the model you configure.

1. Copy `.env.example` to `.env` and configure `SENTINEL_LLM_API_KEY` and `SENTINEL_LLM_MODEL`. Never commit `.env`.
2. In PowerShell, run `$env:PAYMENT_FAILURE_MODE = "database_timeout"`, then `docker compose up -d --build`. This starts the synthetic payment service and its observability infrastructure, not the UI or API.
3. From the repository root run `uv sync --locked`. In separate terminals run `uv run python -m sentinel_ai.mcp_servers.observability` and `uv run uvicorn sentinel_ai.main:app --host 127.0.0.1 --port 8000`.
4. Run `uv run python scripts/generate_traffic.py` to generate payment requests, then run `npm ci` and `npm run dev` inside `frontend`. Open the local URL Vite prints. Sign in with a local demo account and submit an incident for `payment-service`.
5. Check the evidence and the report. Run `uv run pytest -q` for the automated tests and `npm run build` from `frontend` for the frontend production build.

## Deployment limits

The current demo is local only. The API uses a local demo login and an in-memory job store, so jobs disappear on restart. Redis and Celery exist in the repository, but the current dashboard submission route does not use Celery to execute its jobs. PostgreSQL-backed job persistence is not wired into that route.

Do not expose the API, MCP server, or telemetry services publicly with their development settings. For a public portfolio, use the GitHub source plus a recorded walkthrough, or use a separately labeled replay of synthetic example results. Before enabling a hosted live demo, replace development authentication, keep model secrets server-side, and restrict access and spending. See [deployment notes](docs/DEPLOYMENT.md).

## Run the full app with Docker

With Docker Desktop running, copy `.env.example` to `.env` and set `SENTINEL_LLM_API_KEY` and a model you can use. To demonstrate a timeout, add `PAYMENT_FAILURE_MODE=database_timeout` to `.env` before startup.

```sh
docker compose -f compose.yaml -f compose.app.yaml up --build
```

Open **http://127.0.0.1:8080**. The default Docker bind is loopback-only. In development mode, use **Running the demo locally? → Fill demo credentials** on the sign-in screen. Start the traffic generator in another terminal before investigating so Prometheus has traffic to scrape. See [Docker deployment and a second monitoring target](docs/DEPLOYMENT.md) for the complete walkthrough and [system design](docs/SYSTEM_DESIGN.md) for the agent lifecycle and defensive boundaries.
