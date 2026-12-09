# Sentinel AI — Threat Model

| Threat | Mitigation |
| --- | --- |
| Prompt / Tool-Output Injection | System prompts isolate logs, traces, and commits as untrusted data; verifier checks entailment independently. |
| Unauthorized MCP Tool Execution | `validate_observability_tools` enforces an explicit allowlist of approved tool names. |
| Broken Access Control | JWT (`PyJWT`) + Argon2id (`argon2-cffi`) + RBAC (`require_roles`) + job ownership checks. |
| Denial of Service / Unbounded Cost | `max_agent_steps`, `max_verification_attempts=3`, `asyncio.timeout`, and `RedisRateLimiter` (HTTP 429). |
| Unsafe Infrastructure Actions | All recommendations are advisory only; no automated restarts or deployments. |
