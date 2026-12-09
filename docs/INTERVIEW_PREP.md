# Sentinel AI — Technical Interview Preparation

## Key Engineering Trade-offs
1. **Deterministic + Semantic Verification (V3) vs Raw LLM Output (V1)**:
   - Deterministic validation catches fabricated `evidence_id`s, unit/service mismatches, and non-finite numbers at zero LLM cost. Semantic verification catches unsupported causal leaps.
2. **Fail-Open Rate Limiting**:
   - `RedisRateLimiter` fails open on `RedisError` so a Redis outage does not take down incident triage.
3. **Advisory-Only Recommendations**:
   - Human-in-the-loop approval authorizes advisory recommendations only, preventing automated destructive actions.
