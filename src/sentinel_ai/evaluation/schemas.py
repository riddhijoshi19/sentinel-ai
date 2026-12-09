from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class EvalCase(BaseModel):
    case_id: str
    description: str
    category: str
    service: str = "payment-service"
    evidence: list[dict[str, Any]]
    expected_findings: list[str]
    forbidden_claims: list[str] = Field(default_factory=list)
    expected_abstention: bool = False
    expected_tool_calls: list[str] = Field(default_factory=list)
    split: Literal["dev", "held_out"] = "dev"


class JudgeScore(BaseModel):
    faithfulness: float = Field(ge=0.0, le=1.0)
    finding_completeness: float = Field(ge=0.0, le=1.0)
    causal_reasoning: float = Field(ge=0.0, le=1.0)
    unsupported_claims: int = Field(ge=0)
    contradictions: int = Field(ge=0)
    rationale: str


class TokenUsage(BaseModel):
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    available: bool = True


class CaseResult(BaseModel):
    case_id: str
    category: str
    passed: bool
    abstained: bool
    expected_abstention: bool
    finding_recall: float = Field(ge=0.0, le=1.0)
    forbidden_claim_count: int = Field(ge=0)
    tool_call_correctness: float = Field(ge=0.0, le=1.0)
    latency_ms: float = Field(ge=0.0)
    token_usage: TokenUsage = Field(default_factory=lambda: TokenUsage(available=False))
    estimated_cost_usd: float | None = None
    judge_score: JudgeScore | None = None
    error: str | None = None


class AggregateMetrics(BaseModel):
    total_cases: int
    pass_rate: float
    precision: float
    recall: float
    f1_score: float
    finding_recall: float
    forbidden_claim_count: int
    abstention_accuracy: float
    execution_error_rate: float
    tool_call_correctness: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    total_cost_usd: float | None = None
    brier_score: float | None = None


class EvalRunReport(BaseModel):
    variant: Literal["V1", "V2", "V3"]
    dataset_version: str
    dataset_hash: str
    model_id: str
    judge_model_id: str | None = None
    git_commit: str = "unknown"
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metrics: AggregateMetrics
    cases: list[CaseResult]


class RegressionThresholds(BaseModel):
    min_pass_rate: float = 0.8
    max_forbidden_claim_count: int = 0
    max_quality_regression: float = 0.05
    max_execution_error_rate: float = 0.05
    max_p95_latency_regression_ms: float = 500.0
