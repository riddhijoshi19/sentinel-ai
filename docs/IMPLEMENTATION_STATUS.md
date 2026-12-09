# Sentinel AI — Implementation Status

**Current Chapter**: Chapter 10 Complete (Frontend, Deployment & Security)

## Completed Features (Chapters 1–5)
- **Chapter 1 (Production Backend)**: FastAPI app factory (`src/sentinel_ai/main.py`), health endpoint (`src/sentinel_ai/api/health.py`), `pydantic-settings` config (`src/sentinel_ai/core/config.py`), `structlog` logging (`src/sentinel_ai/core/logging.py`), typed schemas (`src/sentinel_ai/schemas/`).
- **Chapter 2 (LLM Engineering)**: `create_chat_model` (`src/sentinel_ai/llm/provider.py`), structured triage (`src/sentinel_ai/agents/triage.py`), prompt-injection resistance rules, mocked triage tests (`tests/test_triage.py` — 4/4 passing).
- **Chapter 3 (Autonomous Agents)**: LangGraph `StateGraph` (`src/sentinel_ai/agents/graph.py`), `InvestigationState` (`src/sentinel_ai/agents/state.py`), bounded `agent_steps`, Prometheus diagnostic tools (`src/sentinel_ai/tools/diagnostics.py`), simulated `payment-service` (`services/payment_service/`).
- **Chapter 4 (MCP)**: `FastMCP` observability server (`src/sentinel_ai/mcp_servers/observability.py`), MCP client with `validate_observability_tools` allowlist (`src/sentinel_ai/integrations/mcp_client.py`).
- **Chapter 5 (Observability)**: OpenTelemetry setup (`src/sentinel_ai/core/telemetry.py`), Jaeger/Loki/GitHub clients (`src/sentinel_ai/integrations/`), `compose.yaml` with Prometheus, Jaeger, Loki, and OTel Collector.

## Partially Implemented / Pre-Existing Issues
- **Investigator Node (`src/sentinel_ai/agents/investigator.py`)**: Line 73 references `INVESTIGATOR_PROMPT`, which is undefined (line 11 defines `EVIDENCE_CORRELATION_RULES`). Causes `NameError` in `test_investigation.py`.
- **MCP Client Tests (`tests/test_mcp_client.py`)**: `make_test_tools()` only mocks 3 Prometheus tools, whereas `EXPECTED_TOOL_ARGUMENTS` in `src/sentinel_ai/integrations/mcp_client.py` now includes Chapter 5 tools (Jaeger, Loki, GitHub), causing `RuntimeError: Required MCP tools are missing`.
- **Linting & Type Checking**:
  - `ruff check .`: 17 errors (mostly import sorting `I001`, `SIM117`, `UP017`).
  - `mypy src tests`: 6 errors across 4 files (`jaeger.py`, `investigator.py`, `graph.py`, `test_triage.py`).

## Missing Features (Chapters 6–10)
- **Chapter 6**: PostgreSQL service in `compose.yaml`, `langgraph-checkpoint-postgres` & `psycopg`, async connection pool in FastAPI lifespan, checkpoint table init script, `AsyncPostgresSaver` integration, human-in-the-loop `interrupt()` / `Command(resume=...)` nodes, review API endpoints, advisory locking / concurrency control.
- **Chapters 7–10**: Not started (evidence registry/verification, evaluation framework, Redis/Celery/Auth/SSE, React frontend/CI/CD/load tests).

## Test Results (Baseline Audit)
- `uv run pytest`: **12 passed, 4 failed, 1 skipped** (in `tests/test_mcp_integration.py`, skipped when MCP server not running).
  - Failures:
    - `tests/test_investigation.py::test_agent_executes_requested_tool` (`NameError: INVESTIGATOR_PROMPT`)
    - `tests/test_investigation.py::test_agent_respects_step_budget` (`NameError: INVESTIGATOR_PROMPT`)
    - `tests/test_mcp_client.py::test_rejects_unapproved_tools` (`RuntimeError: Required MCP tools are missing`)
    - `tests/test_mcp_client.py::test_loads_approved_mcp_tools` (`RuntimeError: Required MCP tools are missing`)
- `uv run ruff check .`: **17 errors**.
- `uv run mypy src tests`: **6 errors**.

## Remaining Tasks
1. Fix pre-existing `INVESTIGATOR_PROMPT` / `test_mcp_client.py` issues as a minimal prerequisite if needed, or address them cleanly at the start of Chapter 6.
2. Execute Chapter 6 implementation upon user approval.
