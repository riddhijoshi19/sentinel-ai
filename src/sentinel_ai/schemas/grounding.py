from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class TrustedEvidenceRecord(BaseModel):
    evidence_id: str
    source: str
    service: str | None = None
    observation: str
    metric_name: str | None = None
    numeric_value: float | None = None
    unit: str | None = None
    observed_at: datetime | None = None
    measurement_window: str | None = None
    tool_call_id: str
    tool_name: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    content_hash: str


class Claim(BaseModel):
    claim_id: str
    statement: str
    claim_type: Literal["observation", "hypothesis"]
    evidence_ids: list[str]
    service: str | None = None
    metric_name: str | None = None
    numeric_value: float | None = None
    unit: str | None = None
    measurement_window: str | None = None


class InvestigationReport(BaseModel):
    summary: str
    claims: list[Claim]
    recommended_actions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    suggested_diagnostics: list[str] = Field(default_factory=list)


class ClaimVerdict(BaseModel):
    claim_id: str
    verdict: Literal[
        "supported",
        "partially_supported",
        "unsupported",
        "contradicted",
    ]
    rationale: str


class VerificationResult(BaseModel):
    verdicts: list[ClaimVerdict]
    overall_supported: bool
    feedback: str | None = None


class GroundingResult(BaseModel):
    status: Literal[
        "verified",
        "insufficient_evidence",
        "provider_error",
    ]
    report: InvestigationReport | None = None
    deterministic_errors: list[str] = Field(default_factory=list)
    verification: VerificationResult | None = None
    attempts: int = 0
    factual_summary: str
