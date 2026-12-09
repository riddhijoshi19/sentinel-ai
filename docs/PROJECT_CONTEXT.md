# Sentinel AI — Project Context

## Purpose
Sentinel AI is an autonomous, evidence-grounded AI incident investigation and root-cause analysis platform for software infrastructure. Given an incident description, it performs structured triage, autonomously selects diagnostic tools via Model Context Protocol (MCP), collects telemetry from observability backends (Prometheus, Jaeger, Loki, GitHub), validates conclusions against evidence, produces recommendations, and requests human approval before finalizing advisory actions.

## Architecture Overview
- **API Layer**: FastAPI (`src/sentinel_ai/main.py`, `src/sentinel_ai/api/health.py`, `src/sentinel_ai/api/incidents.py`) with lifespan management, Pydantic v2 schemas, and dependency injection.
- **Configuration & Logging**: `pydantic-settings` (`src/sentinel_ai/core/config.py`) with `SENTINEL_` prefix and `structlog` (`src/sentinel_ai/core/logging.py`).
- **LLM Integration**: LangChain `ChatOpenAI` (`src/sentinel_ai/llm/provider.py`), default model `gpt-6-luna` (preserved).
- **Agent Workflow**: LangGraph `StateGraph` (`src/sentinel_ai/agents/graph.py`) with `InvestigationState` (`src/sentinel_ai/agents/state.py`), triage node (`src/sentinel_ai/agents/triage.py`), investigator node (`src/sentinel_ai/agents/investigator.py`), and `ToolNode`.
- **MCP & Tools**: `FastMCP` observability server (`src/sentinel_ai/mcp_servers/observability.py`), MCP client with tool allowlisting (`src/sentinel_ai/integrations/mcp_client.py`), and diagnostic tools (`src/sentinel_ai/tools/diagnostics.py`).
- **Observability & Integrations**: OpenTelemetry (`src/sentinel_ai/core/telemetry.py`), Prometheus (`src/sentinel_ai/integrations/prometheus.py`), Jaeger (`src/sentinel_ai/integrations/jaeger.py`), Loki (`src/sentinel_ai/integrations/loki.py`), and GitHub (`src/sentinel_ai/integrations/github.py`).
- **Simulated Infrastructure**: `services/payment_service/` and `compose.yaml` (payment-service, Prometheus, Jaeger, Loki, OpenTelemetry Collector).

## Technology Stack
- **Language & Runtime**: Python >= 3.12, `uv` package manager
- **Web & Validation**: FastAPI >= 0.165.1, Pydantic >= 2.14.4, Pydantic Settings >= 2.16.4, Uvicorn
- **AI & Agents**: LangChain >= 1.5.2, LangGraph >= 1.2.25, `langchain-openai` >= 1.8.7, `langchain-mcp-adapters` >= 0.1.9,<0.4, `mcp` >= 1.12,<2
- **Observability**: OpenTelemetry API/SDK >= 1.45.3, `structlog` >= 26.1.0, Prometheus, Jaeger, Loki
- **Quality & Testing**: `pytest` >= 9.2.0, `pytest-asyncio` >= 1.5.0, `ruff` >= 0.17.6, `mypy` >= 2.4.1

## Current Requirements (Chapters 6–10)
1. **Chapter 6**: Persistent agents (PostgreSQL + `AsyncPostgresSaver`), connection pooling, human-in-the-loop (`interrupt()` / `Command(resume=...)`), concurrency/locking, replay safety.
2. **Chapter 7**: Evidence registry, deterministic validation, semantic verification, bounded regeneration/abstention.
3. **Chapter 8**: AI evaluation framework, golden datasets, deterministic & LLM-as-a-judge metrics, ablation studies, regression gates.
4. **Chapter 9**: Scalable infrastructure (Redis, background worker, durable job lifecycle, JWT auth & RBAC, SSE streaming, rate limiting, caching).
5. **Chapter 10**: React/TypeScript frontend, production Dockerfiles, CI/CD, threat model & security hardening, load testing, deployment docs.
