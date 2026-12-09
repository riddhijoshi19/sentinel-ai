# Explain Sentinel in an interview

**One sentence:** Sentinel is a read-only incident investigator. It checks monitoring evidence, proposes an explanation, and shows its work without changing production systems.

## System design

```mermaid
flowchart LR
  UI[React dashboard] -->|POST incident| API[FastAPI]
  API -->|202 plus job ID| UI
  API --> JOB[In-process investigation job]
  JOB --> G[LangGraph]
  G <-->|Tool call and result| MCP[Private MCP server]
  MCP --> OBS[Selected monitoring source]
  G --> REPORT[Report ready]
  UI -. polls .-> API
```

React renders the form, history, and report. TypeScript checks frontend data shapes. Vite builds the UI; Vite locally and nginx in Docker proxy same-origin API requests. FastAPI authenticates the operator and validates the service and target, then returns a job receipt. The frontend polls; the endpoint does not call a separate Celery worker in the active demo path.

## Agent design

The model gets an incident and a limited list of tools. It can choose a different next tool based on the preceding result. LangGraph controls the loop, gives it a step limit, and manages working state. FastMCP exposes Python functions over a common protocol. The function contains the monitoring query; the model does not write one. The evidence registry records observations and IDs, and the verifier checks reports before returning them to the operator. No separate approval is required.

**Why MCP?** It was a deliberate way to separate the agent from tool hosting and learn standard discovery and invocation. A single-process application could have used direct Python calls instead.

## Development lifecycle

1. Define a specific human outcome: “Tell the on-call engineer what happened, with evidence or an explicit gap.”
2. Build one scenario: synthetic error, telemetry, read-only tools, report.
3. Check normal, empty, and failed tool results. Separately test model behavior and the application paths. An observed HTTP 202 alone never proves the model ran.
4. Connect a second metrics source through controlled configuration. Compare the observed tool calls and report before broadening scope.
5. Publish only what was verified. Keep the prototype local or behind restricted access until the hosting checklist is satisfied.

## Trust boundaries and limitations

| Boundary | Implemented in the current version |
|---|---|
| Browser to API | Same-origin API proxy, one authenticated operator and owner-only incident history. |
| Model to tools | Expected MCP tool names/schemas; custom mode only supplies the error-rate tool. Backend selects an operator-approved connection. No arbitrary URL or PromQL from the model. |
| Tools to monitoring | Read-only query, bounded window, timeouts, no redirect following for Prometheus, no host MCP port in Compose. Secrets enter on the server only. |
| Evidence to report | Tool data is treated as data, not instructions. Missing custom metrics stay unknown. Automated verification reduces mistakes but does not guarantee accuracy. The operator decides how to act. |
| Demo to public hosting | Production startup rejects unsafe default auth configurations; production does not accept development logins. Network access, HTTPS, quotas and separation between organizations must be designed separately. No live production hardening claim. |

Job records are in memory. The demo has no automated Jira trigger, source-code changes, or public multi-tenant onboarding. The connected target currently supports Prometheus metrics only.
