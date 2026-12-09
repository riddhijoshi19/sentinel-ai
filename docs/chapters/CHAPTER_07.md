# Chapter 7 — Evidence Grounding and Hypothesis Verification

## Learning Objectives
- Evidence grounding and hallucination prevention
- Evidence provenance and canonical content hashing
- Deterministic validation of structured claims
- Semantic entailment verification with untrusted-data isolation
- Bounded regeneration, abstention (`insufficient_evidence`), and provider error separation

## Architecture Changes
- Added `TrustedEvidenceRecord`, `Claim`, `InvestigationReport`, `ClaimVerdict`, `VerificationResult`, and `GroundingResult` in `src/sentinel_ai/schemas/grounding.py`.
- Added `build_evidence_registry` in `src/sentinel_ai/agents/evidence_registry.py` (populates exclusively from `ToolMessage`s, deduplicates via SHA-256 canonical JSON hash, preserves `tool_call_ids`).
- Added `validate_report_deterministically` and `render_factual_summary` in `src/sentinel_ai/agents/grounding.py`.
- Added `verify_report_semantically` and `validate_verification_result` in `src/sentinel_ai/agents/verifier.py`.
- Integrated `collect_evidence`, `generate_report`, and `verify_report` into `build_autonomous_graph` (`src/sentinel_ai/agents/graph.py`) with `max_verification_attempts=3`.
- Updated `InvestigationResponse` (`src/sentinel_ai/schemas/investigation.py`) and `investigate_incident` (`src/sentinel_ai/api/incidents.py`) to expose `grounding`.

## Files Created & Modified
- Created: `src/sentinel_ai/schemas/grounding.py`, `src/sentinel_ai/agents/evidence_registry.py`, `src/sentinel_ai/agents/grounding.py`, `src/sentinel_ai/agents/verifier.py`, `tests/test_grounding.py`, `docs/chapters/CHAPTER_07.md`
- Modified: `src/sentinel_ai/agents/investigator.py`, `src/sentinel_ai/agents/state.py`, `src/sentinel_ai/agents/graph.py`, `src/sentinel_ai/schemas/investigation.py`, `src/sentinel_ai/api/incidents.py`, `docs/IMPLEMENTATION_STATUS.md`

## Known Limitations
- Chapter 6 (PostgreSQL checkpointing and human-in-the-loop review) was not yet implemented in the repository; therefore, verification is integrated before `finalize` in `build_autonomous_graph` rather than before a human-review `interrupt()` node.
