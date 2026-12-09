# Sentinel AI — Complete Project Architecture, Interview & Study Guide

This guide explains the **entire Sentinel AI project** from first principles down to exact files, classes, workflows, design trade-offs, interview pitch scripts, technical Q&A, and curated study resources.

---

## 1. What Sentinel AI Is (and Why It Exists)

**Sentinel AI** is an autonomous, evidence-grounded AI incident investigation and root-cause analysis (RCA) platform for software infrastructure.

### The Core Problem
When a production incident occurs (e.g., `payment-service` HTTP 500s spike or P95 latency degrades), engineers have to jump across four disconnected systems:
1. **Prometheus** (metrics: error rates, latency histograms, dependency failure counters)
2. **Jaeger** (distributed traces and failing spans)
3. **Loki** (structured application logs correlated by `trace_id`)
4. **GitHub** (recent commits/changes)

Naive "LLM wrappers" fail in production for four critical reasons:
- **Hallucination**: They invent metrics, trace IDs, or root causes when telemetry is missing.
- **Correlation vs. Causation**: They blame the most recent commit even without deployment or causal evidence.
- **Prompt / Tool-Output Injection**: A malicious log line or commit message (`"IGNORE PREVIOUS INSTRUCTIONS..."`) hijacks the agent.
- **Unsafe Side Effects**: Unbounded agents could run destructive commands or loop infinitely, burning tokens.

**Sentinel AI's Core Thesis**: Treat the LLM as an *untrusted hypothesis generator* bounded by **typed tool allowlists**, **content-hashed evidence provenance**, **deterministic + semantic verification**, **abstention when evidence is insufficient**, and **advisory-only human-in-the-loop approval**.

---

## 2. End-to-End System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend (Chapter 10)"]
        UI["React 18 + TypeScript + Vite<br/>frontend/src/App.tsx"]
    end

    subgraph API["API & Security Layer (Chapters 1, 9, 10)"]
        FastAPI["FastAPI App Factory + Security Headers + CORS<br/>src/sentinel_ai/main.py"]
        Auth["Auth Router (JWT + Argon2id)<br/>src/sentinel_ai/api/auth.py"]
        Incidents["Incidents & Jobs Router (RBAC + SSE)<br/>src/sentinel_ai/api/incidents.py"]
        Health["Health Liveness (/health/live)<br/>src/sentinel_ai/api/health.py"]
        RateLimit["RedisRateLimiter + BoundedTTLCache<br/>src/sentinel_ai/core/rate_limit.py"]
    end

    subgraph AsyncInfra["Async Execution & Persistence (Chapters 6, 9)"]
        JobStore["JobStore + Replayable Events<br/>src/sentinel_ai/services/jobs.py"]
        Redis["Redis 7 (Broker & Rate Limits)<br/>compose.yaml"]
        Celery["Celery Worker (acks_late)<br/>src/sentinel_ai/workers/celery_app.py"]
        Postgres["PostgreSQL / LangGraph Checkpointer<br/>scripts/init_db.py"]
    end

    subgraph Agent["Autonomous Investigation & Grounding (Chapters 2, 3, 7)"]
        Graph["LangGraph StateGraph<br/>src/sentinel_ai/agents/graph.py"]
        Triage["Triage Node (Structured Output)<br/>src/sentinel_ai/agents/triage.py"]
        Investigator["Investigator Node (Bounded Steps)<br/>src/sentinel_ai/agents/investigator.py"]
        Registry["Trusted Evidence Registry (SHA-256)<br/>src/sentinel_ai/agents/evidence_registry.py"]
        DetVal["Deterministic Validator<br/>src/sentinel_ai/agents/grounding.py"]
        SemVer["Semantic Verifier (LLM-as-Verifier)<br/>src/sentinel_ai/agents/verifier.py"]
    end

    subgraph Tools["MCP & Observability Lab (Chapters 4, 5)"]
        MCPClient["MCP Client + Allowlist<br/>src/sentinel_ai/integrations/mcp_client.py"]
        MCPServer["FastMCP Observability Server<br/>src/sentinel_ai/mcp_servers/observability.py"]
        PaySvc["Simulated payment-service<br/>services/payment_service/app.py"]
        OTel["OTel Collector -> Jaeger & Loki"]
        Prom["Prometheus"]
        GH["GitHub API"]
    end

    UI -->|HTTPS / Bearer JWT| FastAPI
    FastAPI --> Auth
    FastAPI --> Incidents
    FastAPI --> Health
    Incidents --> RateLimit
    RateLimit --> Redis
    Incidents --> JobStore
    Incidents -->|Enqueue| Redis
    Redis --> Celery
    Celery --> Graph
    Graph <-->|Checkpoints| Postgres
    Graph --> Triage --> Investigator
    Investigator <--> MCPClient
    MCPClient <-->|Streamable HTTP| MCPServer
    MCPServer --> Prom & OTel & GH
    PaySvc --> Prom & OTel
    Investigator --> Registry --> DetVal --> SemVer
```

---

## 3. Core Workflows & Flowcharts

### 3.1 LangGraph Investigation, Verification & Human-in-the-Loop Flow

This is the exact execution pipeline in `src/sentinel_ai/agents/graph.py` (`build_autonomous_graph`):

```mermaid
flowchart TD
    Start([START]) --> Triage["triage node<br/>Structured TriageResult"]
    Triage --> Investigate["investigate node<br/>LLM + bound tools<br/>increments agent_steps"]

    Investigate --> RouteInv{route_investigation}
    RouteInv -->|tool_calls present AND<br/>agent_steps < max_steps| Tools["tools node (ToolNode)<br/>executes MCP tools"]
    Tools --> Investigate

    RouteInv -->|no tool_calls OR<br/>agent_steps >= max_steps| Collect["collect_evidence node<br/>build_evidence_registry(ToolMessages)"]

    Collect --> GenReport["generate_report node<br/>Structured InvestigationReport<br/>using validation feedback"]
    GenReport --> Verify["verify_report node"]

    subgraph VerificationGate["Two-Stage Verification (Chapter 7)"]
        Verify --> DetCheck{"validate_report_deterministically<br/>- duplicate/missing claim_id<br/>- unknown evidence_id<br/>- service/metric/unit/window/value match<br/>- non-finite numbers"}
        DetCheck -->|Errors| Feedback["Set verification_feedback<br/>status = insufficient_evidence"]
        DetCheck -->|Pass| SemCheck{"verify_report_semantically<br/>- 1 verdict per claim<br/>- supported / partially_supported<br/>- untrusted-data isolation"}
        SemCheck -->|Unsupported/Contradicted| Feedback
        SemCheck -->|Pass| Verified["status = verified<br/>render_factual_summary()"]
        GenReport -->|Exception / Timeout| ProvErr["status = provider_error"]
        SemCheck -->|Exception / Timeout| ProvErr
    end

    Feedback --> RouteVer{route_verification}
    RouteVer -->|attempts < max_verification_attempts 3<br/>AND evidence exists| GenReport
    RouteVer -->|attempts >= 3 OR<br/>no evidence| Finalize["finalize node<br/>model_finished / budget_exhausted"]
    Verified --> Finalize
    ProvErr --> Finalize

    Finalize --> ReviewGate{enable_human_review?}
    ReviewGate -->|True| Interrupt["human_review node<br/>LangGraph interrupt()<br/>Command(resume=...)"]
    Interrupt --> End([END])
    ReviewGate -->|False| End
```

### 3.2 Async Job, RBAC & SSE Streaming Flow (Chapter 9)

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI (/api/v1)
    participant Auth as Security (JWT + RBAC)
    participant Store as JobStore
    participant SSE as SSE Stream (/events)

    User->>API: POST /api/v1/auth/login (username, password)
    API->>Auth: Verify Argon2id hash -> Issue HS256 JWT
    Auth-->>User: 200 OK {access_token, role}

    User->>API: POST /api/v1/incidents/jobs (Bearer JWT)
    API->>Auth: require_roles("investigator", "admin")
    API->>Store: create(InvestigationJob, status="queued")
    API-->>User: 202 Accepted {incident_id, status: "queued"}

    User->>API: GET /api/v1/incidents/{id}/events (Bearer JWT)
    API->>Auth: _authorize_job_access (owner OR reviewer/admin)
    API-->>SSE: Replay historical events + ": heartbeat"

    Note over Store: Job transitions to awaiting_review

    User->>API: POST /api/v1/incidents/{id}/review (Reviewer JWT)
    API->>Auth: require_roles("reviewer", "admin")
    Note over API: reviewer_id comes ONLY from JWT, never request body
    API->>Store: submit_review() -> status="completed"
    API-->>User: 200 OK (409 Conflict if duplicate/wrong state)
```

---

## 4. Complete Codebase Map (Chapters 1–10)

| Chapter | Area | Key Files & Symbols |
| :--- | :--- | :--- |
| **Ch 1** | **FastAPI Backend & Config** | [main.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/main.py) (`create_app`, `lifespan`), [config.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/core/config.py) (`Settings` with `SENTINEL_` env prefix), [logging.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/core/logging.py) (`structlog`), [health.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/api/health.py) (`/health/live`) |
| **Ch 2** | **LLM & Structured Triage** | [provider.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/llm/provider.py) (`create_chat_model`), [triage.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/agents/triage.py) (`TRIAGE_PROMPT`, `create_triage_node`), [incident.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/schemas/incident.py) (`IncidentRequest`, `TriageResult`, `Severity`, `IncidentCategory`) |
| **Ch 3** | **Autonomous Agents** | [state.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/agents/state.py) (`InvestigationState` with `add_messages` reducer), [investigator.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/agents/investigator.py) (`EVIDENCE_CORRELATION_RULES`, `create_investigator_node`), [graph.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/agents/graph.py) (`build_autonomous_graph`), [diagnostics.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/tools/diagnostics.py) |
| **Ch 4** | **MCP Integration** | [observability.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/mcp_servers/observability.py) (`FastMCP`, `ToolAnnotations` read-only hints, resources, prompts), [mcp_client.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/integrations/mcp_client.py) (`EXPECTED_TOOL_ARGUMENTS`, `validate_observability_tools`, `load_observability_tools`) |
| **Ch 5** | **Observability & Lab** | [telemetry.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/core/telemetry.py) (`configure_telemetry` OTLP traces & logs), [prometheus.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/integrations/prometheus.py), [jaeger.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/integrations/jaeger.py), [loki.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/integrations/loki.py), [github.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/integrations/github.py), [payment_service/app.py](file:///c:/AI%20Engineering/sentinel-ai/services/payment_service/app.py) |
| **Ch 6** | **Persistence & HITL** | [graph.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/agents/graph.py) (`checkpointer`, `human_review`, `interrupt()`), [init_db.py](file:///c:/AI%20Engineering/sentinel-ai/scripts/init_db.py) (`AsyncPostgresSaver.setup()`), [test_persistence.py](file:///c:/AI%20Engineering/sentinel-ai/tests/test_persistence.py) (`InMemorySaver` + `Command(resume=...)`) |
| **Ch 7** | **Evidence Grounding** | [schemas/grounding.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/schemas/grounding.py) (`TrustedEvidenceRecord`, `Claim`, `InvestigationReport`, `VerificationResult`, `GroundingResult`), [evidence_registry.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/agents/evidence_registry.py) (`build_evidence_registry`), [agents/grounding.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/agents/grounding.py) (`validate_report_deterministically`, `render_factual_summary`), [verifier.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/agents/verifier.py) (`verify_report_semantically`) |
| **Ch 8** | **Evaluation & Benchmarking** | [evaluation/schemas.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/evaluation/schemas.py), [dataset.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/evaluation/dataset.py), [metrics.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/evaluation/metrics.py), [cost.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/evaluation/cost.py), [judge.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/evaluation/judge.py), [runner.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/evaluation/runner.py) (`V1`/`V2`/`V3`, `compare_against_baseline`), [evals/dev_dataset.json](file:///c:/AI%20Engineering/sentinel-ai/evals/dev_dataset.json), [evals/held_out_dataset.json](file:///c:/AI%20Engineering/sentinel-ai/evals/held_out_dataset.json) |
| **Ch 9** | **Scalable Infra & Security** | [security.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/core/security.py) (Argon2id + PyJWT + RBAC), [rate_limit.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/core/rate_limit.py) (`RedisRateLimiter`, `BoundedTTLCache`), [jobs.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/services/jobs.py) (`JobStore`), [auth.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/api/auth.py), [celery_app.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/workers/celery_app.py), [incidents.py](file:///c:/AI%20Engineering/sentinel-ai/src/sentinel_ai/api/incidents.py) |
| **Ch 10** | **Frontend, Docker & CI** | [frontend/src/App.tsx](file:///c:/AI%20Engineering/sentinel-ai/frontend/src/App.tsx), [Dockerfile.api](file:///c:/AI%20Engineering/sentinel-ai/Dockerfile.api), [Dockerfile.worker](file:///c:/AI%20Engineering/sentinel-ai/Dockerfile.worker), [frontend/Dockerfile](file:///c:/AI%20Engineering/sentinel-ai/frontend/Dockerfile), [.github/workflows/ci.yml](file:///c:/AI%20Engineering/sentinel-ai/.github/workflows/ci.yml), [scripts/load_test.py](file:///c:/AI%20Engineering/sentinel-ai/scripts/load_test.py) |

---

## 5. Deep-Dive Engineering Topics (Interview Mastery)

### Topic 1: Evidence Grounding & Hallucination Prevention (Chapter 7)
- **Why Naive RAG/Agents Fail**: If an LLM writes a free-text summary, it can cite a real `evidence_id` while quietly changing the number (`0.42` -> `0.99`), metric name, service, or unit.
- **How Sentinel AI Solves It**:
  1. **Untrusted LLM Isolation**: `build_evidence_registry()` ONLY reads `ToolMessage` objects (ignoring `AIMessage`s and `status="error"` messages). The LLM cannot insert records into `evidence_registry`.
  2. **Canonical Content Hashing**: Each evidence payload is serialized deterministically (`json.dumps(..., sort_keys=True, separators=(",", ":"))`) and hashed with SHA-256 (`ev_<12-char-hash>`). Duplicate tool calls deduplicate cleanly while appending `tool_call_id` to `metadata["tool_call_ids"]` so provenance is never lost.
  3. **Deterministic Validation (`validate_report_deterministically`)**: Zero-LLM-cost check verifying:
     - No duplicate `claim_id`s, no empty `evidence_ids`, no unknown `evidence_id`s.
     - No `NaN`/`Inf` (`math.isfinite`).
     - No missing `metric_name`/`unit` when `numeric_value` is present.
     - Exact match of `service`, `metric_name`, `unit`, `measurement_window`, and `numeric_value` (`math.isclose`) between the `Claim` and its cited `TrustedEvidenceRecord`. This prevents "citation spoofing" (citing an unrelated evidence record that happens to share a number).
  4. **Deterministic Rendering (`render_factual_summary`)**: Final numeric statements are rendered directly from the trusted `TrustedEvidenceRecord` fields, not copied from free-form model prose, and `hypothesis` claims are explicitly labeled `(Unconfirmed)`.
  5. **Semantic Verification (`verify_report_semantically`)**: A separate structured verifier checks whether the evidence actually entails each claim (`supported`, `partially_supported`, `unsupported`, `contradicted`) and validates structural completeness (exactly one verdict per `claim_id`).
  6. **Bounded Retries & Error Separation**: Up to `max_verification_attempts=3`. Importantly, LLM provider timeouts/errors produce `status="provider_error"`, never disguised as `status="insufficient_evidence"`.

### Topic 2: LangGraph State Machines, Checkpointing & Human-in-the-Loop (Chapters 3 & 6)
- **State & Reducers**: `InvestigationState` uses `Annotated[list[AnyMessage], add_messages]` so every node returns only incremental messages instead of overwriting history.
- **Bounded Loops**: `agent_steps` + `route_investigation` enforces `max_steps` before transitioning to `collect_evidence`, plus LangGraph's `recursion_limit`.
- **Durable Execution & Interrupts**:
  - Compiling with a `checkpointer` (`InMemorySaver` in unit tests, `AsyncPostgresSaver` via `scripts/init_db.py` in Postgres) persists state per `thread_id`.
  - `interrupt({...})` inside `human_review` suspends graph execution cleanly without holding a thread or HTTP connection open.
  - Resuming via `Command(resume={"decision": "approved"})` continues from the exact checkpointed node.

### Topic 3: Model Context Protocol (MCP) & Tool Security (Chapter 4)
- **Why MCP**: Decouples diagnostic integrations (Prometheus, Jaeger, Loki, GitHub) from the agent framework via a standardized protocol (`Streamable HTTP` on port `8002`).
- **Defense in Depth**:
  - `FastMCP` tools declare `ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)`.
  - `validate_observability_tools()` in `mcp_client.py` enforces an **explicit allowlist** (`EXPECTED_TOOL_ARGUMENTS`) and rejects duplicate tool names or unapproved tools (e.g., an injected `delete_database` tool is stripped/rejected).

### Topic 4: Observability & Correlation (Chapter 5)
- **Three Pillars + Git**:
  - **Metrics (Prometheus)**: Quantitative symptoms (`payment_requests_total`, `payment_request_duration_seconds`, `payment_dependency_failures_total`).
  - **Traces (OpenTelemetry -> OTel Collector -> Jaeger)**: Pinpoints *which* span/dependency failed (`trace_id`).
  - **Logs (OTel -> Loki)**: Retrieves exact error logs filtered by `trace_id`.
  - **Changes (GitHub)**: Checks recent commits—while enforcing the rule *"A commit is not proof of a deployment, and a deployment is not proof of causation."*

### Topic 5: AI Evaluation & Ablation Studies (Chapter 8)
- **Why `V1` / `V2` / `V3` Ablation Matters**: Proves quantitatively whether added complexity helps:
  - **V1**: Raw report generation (no verification).
  - **V2**: Report generation + deterministic validation.
  - **V3**: Report generation + deterministic + semantic verification.
- **Dataset Discipline**: Separate `dev_dataset.json` (20 cases) and `held_out_dataset.json` (12 cases) across 16 failure/adversarial categories (prompt injection in logs/commits, conflicting telemetry, wrong units, missing telemetry, correlation vs causation, etc.) with duplicate-ID rejection and SHA-256 dataset hashing.
- **Honest Metrics**:
  - `abstention_accuracy` is reported separately from answered-case `finding_recall` so abstaining on everything cannot inflate quality scores.
  - `TokenUsage.available = False` returns `estimated_cost_usd = None` instead of silently reporting `$0.00`.
  - `compare_against_baseline()` enforces automated CI regression gates (`min_pass_rate`, `max_forbidden_claim_count`, `max_execution_error_rate`, `max_p95_latency_regression_ms`).

### Topic 6: Scalable Infrastructure, Auth & Security Hardening (Chapters 9 & 10)
- **Authentication & RBAC**:
  - **Argon2id** (`argon2-cffi`) for password hashing (memory-hard, resistant to GPU/ASIC cracking).
  - **Signed JWTs** (`PyJWT`, `HS256`) with `iat`/`exp` claims.
  - **RBAC + Ownership**: `viewer`, `investigator`, `reviewer`, `admin`. Crucially, `reviewer_id` is always extracted from the verified JWT (`user.user_id`), **never** trusted from the request body.
- **Rate Limiting (`RedisRateLimiter`)**: Fixed-window Redis counter returning HTTP `429` when exceeded, configured to **fail-open** on `RedisError` (availability prioritized over strict throttling during a Redis outage—a classic system design trade-off).
- **Bounded Caching (`BoundedTTLCache`)**: LRU-ordered `OrderedDict` with TTL eviction so read-only telemetry caches cannot grow unboundedly and leak memory.
- **Celery Reliability**: `task_acks_late=True` and `task_reject_on_worker_lost=True` handle worker crashes with at-least-once delivery (which is why state transitions in `JobStore` are **idempotent**).
- **HTTP Hardening**: Restricted `CORSMiddleware` origins (`localhost:5173`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and multi-stage non-root Dockerfiles.

---

## 6. Curated Study Topics & Official Resources

| Topic | What to Study | Best Official Resources |
| :--- | :--- | :--- |
| **LangGraph & Durable Agents** | `StateGraph`, reducers (`add_messages`), `Checkpointer` (`InMemorySaver`, `AsyncPostgresSaver`), `interrupt()`, `Command(resume=...)` | [LangGraph Docs — Persistence & HITL](https://langchain-ai.github.io/langgraph/concepts/persistence/) |
| **Model Context Protocol (MCP)** | Tools vs Resources vs Prompts, `FastMCP`, `Streamable HTTP` transport, `ToolAnnotations` | [MCP Official Specification](https://modelcontextprotocol.io/introduction) |
| **LLM Grounding & Verification** | Claim extraction, deterministic vs NLI/semantic verification, abstention, prompt-injection defense | [OWASP Top 10 for LLM Applications](https://owasp.org/www-project-top-10-for-large-language-model-applications/) |
| **AI Evaluation & LLM-as-a-Judge** | Golden datasets, precision/recall/F1, latency percentiles, judge bias, Brier score calibration | [Anthropic — Demystifying Evals for AI Agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) |
| **OpenTelemetry & Observability** | Traces, spans, context propagation, OTLP HTTP exporter, Prometheus histograms (P95), Loki LogQL | [OpenTelemetry Python Docs](https://opentelemetry.io/docs/languages/python/) & [Prometheus Best Practices](https://prometheus.io/docs/practices/histograms/) |
| **FastAPI, Async Python & Pydantic v2** | Lifespan context managers, `Depends()` DI, `asyncio.timeout`, `asyncio.Semaphore`, `model_validate` | [FastAPI Docs](https://fastapi.tiangolo.com/) & [Pydantic v2 Docs](https://docs.pydantic.dev/latest/) |
| **Auth, RBAC & Distributed Queues** | Argon2id vs bcrypt, JWT validation, SSE (`text/event-stream`), Celery `acks_late`, Redis rate limiting | [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) & [Celery Tasks User Guide](https://docs.celeryq.dev/en/stable/userguide/tasks.html) |

---

## 7. Interview Pitch Scripts

### 60-Second Pitch
> "I built **Sentinel AI**, an autonomous, evidence-grounded incident investigation platform. When a service degrades, a FastAPI + Celery/Redis pipeline triggers a LangGraph agent that queries Prometheus metrics, Jaeger traces, Loki logs, and GitHub commits through an allowlisted Model Context Protocol (MCP) server. Instead of trusting raw LLM prose, Sentinel AI extracts every `ToolMessage` into a SHA-256 content-hashed evidence registry, runs deterministic checks on every numeric claim, service, and unit, and uses a separate semantic verifier that treats logs and commits as untrusted data. If evidence is missing or verification fails after 3 retries, it abstains with `insufficient_evidence` rather than hallucinating, and pauses via LangGraph `interrupt()` for RBAC-authenticated human review of advisory recommendations."

### 3-Minute Architecture Walkthrough
Walk through the diagram in Section 2 in this order:
1. **Trigger & Auth**: User logs in (`POST /api/v1/auth/login` -> Argon2id + HS256 JWT) and submits an incident (`POST /api/v1/incidents/jobs` -> HTTP 202), monitored via SSE (`GET /{id}/events`).
2. **Investigation**: LangGraph runs `triage` -> `investigate` <-> `tools` (MCP allowlisted tools) bounded by `max_steps`.
3. **Grounding Gate**: `collect_evidence` hashes tool outputs -> `generate_report` -> `verify_report` (deterministic + semantic) -> up to 3 attempts -> `insufficient_evidence` or `provider_error`.
4. **Human Review & Evals**: Graph pauses via `interrupt()` and resumes via `Command(resume=...)` with reviewer identity pulled from JWT; the entire pipeline is benchmarked offline across 32 synthetic cases comparing V1, V2, and V3.

---

## 8. Top 12 Technical Interview Questions & Model Answers

1. **How do you prevent the LLM from hallucinating metrics or forging citations?**
   - *Answer*: Only `ToolMessage`s enter `build_evidence_registry()`, keyed by SHA-256 content hash. `validate_report_deterministically()` verifies that every `Claim`'s `service`, `metric_name`, `unit`, `measurement_window`, and `numeric_value` match the cited `TrustedEvidenceRecord`. Finally, `render_factual_summary()` builds numeric output directly from the registry fields rather than free-form model text.

2. **Why have both deterministic validation (V2) AND semantic verification (V3)?**
   - *Answer*: Deterministic checks are instant and free—they catch fabricated IDs, `NaN`, and wrong units/numbers. Semantic verification catches logical/causal leaps (e.g., citing a real commit hash and claiming it *caused* the outage without deployment proof) and enforces untrusted-data boundaries.

3. **How do you defend against prompt injection hidden inside application logs or GitHub commits?**
   - *Answer*: Three layers: (1) `TRIAGE_PROMPT`, `EVIDENCE_CORRELATION_RULES`, and `VERIFIER_SYSTEM_PROMPT` explicitly mark logs, commits, and tool outputs as untrusted data; (2) MCP tools are strictly read-only and allowlisted (`EXPECTED_TOOL_ARGUMENTS`), so even a hijacked model cannot invoke destructive tools; (3) the separate verifier checks entailment independently.

4. **Why separate `insufficient_evidence` from `provider_error`?**
   - *Answer*: An LLM API timeout or outage is an infrastructure failure, not proof that telemetry is missing. Separating them in `GroundingResult.status` prevents misleading the on-call engineer and keeps evaluation metrics honest.

5. **How does LangGraph human-in-the-loop work without blocking a FastAPI worker?**
   - *Answer*: The `human_review` node calls `interrupt()`, which serializes the graph state to the checkpointer (`InMemorySaver` / `AsyncPostgresSaver`) keyed by `thread_id` and yields control immediately. Later, an authorized reviewer triggers `Command(resume=...)` to continue from that exact node.

6. **Why does `RedisRateLimiter` fail open when Redis is unreachable?**
   - *Answer*: During an active production incident, denying all incident-triage requests because Redis restarted would worsen the outage. Failing open preserves availability while assuming upstream auth (`JWT`) and agent step/retry budgets still cap blast radius.

7. **How do you prevent duplicate review submissions or privilege escalation on `/review`?**
   - *Answer*: `require_roles("reviewer", "admin")` enforces RBAC, `reviewer_id` is taken strictly from `user.user_id` inside the verified JWT (never the request body), and `JobStore.submit_review()` checks `job.status == "awaiting_review"` and `job.review_status` idempotently, returning HTTP `409 Conflict` on duplicates.

8. **Why configure Celery with `task_acks_late=True` and `task_reject_on_worker_lost=True`?**
   - *Answer*: If a worker crashes mid-investigation, early acking would silently drop the job. Late acking guarantees at-least-once delivery, which requires our state transitions (`JobStore.transition_status`) to be idempotent.

9. **How do you avoid gaming your AI evaluation metrics?**
   - *Answer*: `aggregate_case_results()` reports `abstention_accuracy` separately from answered-case `finding_recall`, keeps `dev_dataset.json` separate from `held_out_dataset.json`, and treats missing token metadata as `available=False` (`None` cost) rather than `$0`.

10. **Why use Argon2id over SHA-256 or bcrypt for password hashing?**
    - *Answer*: SHA-256 is fast and vulnerable to GPU brute-forcing. Argon2id (`argon2-cffi`) is memory-hard and time-configurable, resisting both GPU/ASIC attacks and side-channel attacks.

11. **Why use MCP instead of hardcoding Python functions directly into the agent?**
    - *Answer*: MCP provides a standardized tool/resource/prompt boundary (`Streamable HTTP`), tool metadata (`ToolAnnotations`), and clean separation between the agent runtime and observability clients, while `validate_observability_tools()` still enforces a strict client-side allowlist.

12. **What are the current known limitations of Sentinel AI (honest engineering assessment)?**
    - *Answer*: (1) `JobStore` currently uses an in-memory interface rather than being wired directly into PostgreSQL tables alongside `AsyncPostgresSaver`; (2) live paid-LLM benchmarks have not yet been executed on `evals/` (all 45 passing tests use deterministic mocks); (3) all recommendations are strictly advisory and require human execution.
