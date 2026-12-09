import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from sentinel_ai.evaluation.cost import aggregate_token_usage, calculate_cost_usd
from sentinel_ai.evaluation.dataset import load_dataset
from sentinel_ai.evaluation.metrics import (
    aggregate_case_results,
    compute_brier_score,
    compute_percentile,
    compute_precision_recall_f1,
)
from sentinel_ai.evaluation.runner import compare_against_baseline, run_evaluation
from sentinel_ai.evaluation.schemas import (
    CaseResult,
    EvalCase,
    RegressionThresholds,
    TokenUsage,
)
from sentinel_ai.schemas.grounding import (
    Claim,
    ClaimVerdict,
    InvestigationReport,
    VerificationResult,
)


def test_load_golden_datasets():
    dev = load_dataset(Path("evals/dev_dataset.json"))
    held_out = load_dataset(Path("evals/held_out_dataset.json"))
    assert len(dev) >= 20
    assert len(held_out) >= 10
    assert len(dev) + len(held_out) >= 30


def test_dataset_rejects_duplicate_ids(tmp_path: Path):
    bad = tmp_path / "dup.json"
    case = {
        "case_id": "dup_1",
        "description": "test",
        "category": "healthy_service",
        "evidence": [],
        "expected_findings": [],
    }
    bad.write_text(json.dumps([case, case]), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate case_id"):
        load_dataset(bad)


def test_dataset_rejects_invalid_schema(tmp_path: Path):
    from pydantic import ValidationError

    bad = tmp_path / "invalid.json"
    bad.write_text(json.dumps([{"description": "missing case_id"}]), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_dataset(bad)


def test_metrics_and_percentiles():
    assert compute_percentile([10.0, 20.0, 30.0, 40.0], 50.0) == 25.0
    p, r, f1 = compute_precision_recall_f1(8, 2, 2)
    assert p == 0.8
    assert r == 0.8
    assert f1 == pytest.approx(0.8)
    brier = compute_brier_score([0.9, 0.1], [1, 0])
    assert brier == pytest.approx(0.01)


def test_token_usage_and_cost_calculation():
    u1 = TokenUsage(
        prompt_tokens=100, completion_tokens=50, total_tokens=150, available=True
    )
    u2 = TokenUsage(available=False)
    agg = aggregate_token_usage([u1, u2])
    assert agg.available is True
    assert agg.total_tokens == 150
    assert calculate_cost_usd(agg, 0.01, 0.02) == pytest.approx(0.002)
    assert calculate_cost_usd(TokenUsage(available=False), 0.01, 0.02) is None


@pytest.mark.asyncio
async def test_evaluation_runner_v1_v2_v3_and_timeout():
    case = EvalCase(
        case_id="c1",
        description="High error rate",
        category="high_error_rates",
        service="payment-service",
        evidence=[
            {
                "source": "prometheus",
                "service": "payment-service",
                "metric_name": "error_rate",
                "numeric_value": 0.45,
                "unit": "ratio",
                "measurement_window": "5m",
            }
        ],
        expected_findings=["error_rate"],
        expected_abstention=False,
    )

    from langchain_core.messages import ToolMessage

    from sentinel_ai.agents.evidence_registry import build_evidence_registry

    ev = build_evidence_registry(
        [ToolMessage(content=json.dumps(case.evidence[0]), name="t", tool_call_id="1")]
    )[0]

    report = InvestigationReport(
        summary="error_rate is 0.45",
        claims=[
            Claim(
                claim_id="cl1",
                statement="error_rate is 0.45",
                claim_type="observation",
                evidence_ids=[ev.evidence_id],
                service="payment-service",
                metric_name="error_rate",
                numeric_value=0.45,
                unit="ratio",
                measurement_window="5m",
            )
        ],
    )
    ver = VerificationResult(
        verdicts=[ClaimVerdict(claim_id="cl1", verdict="supported", rationale="ok")],
        overall_supported=True,
    )

    model = Mock()
    structured = Mock()
    structured.ainvoke = AsyncMock(side_effect=[report, report, report, ver])
    model.with_structured_output.return_value = structured

    r1 = await run_evaluation([case], model, "V1", concurrency=2)
    r2 = await run_evaluation([case], model, "V2", concurrency=2)
    r3 = await run_evaluation([case], model, "V3", concurrency=2)
    assert r1.metrics.pass_rate == 1.0
    assert r2.metrics.pass_rate == 1.0
    assert r3.metrics.pass_rate == 1.0

    # Test timeout handling
    async def _slow(*args, **kwargs):
        await asyncio.sleep(0.2)
        return report

    structured.ainvoke = _slow
    r_to = await run_evaluation([case], model, "V1", timeout_seconds=0.01)
    assert r_to.metrics.execution_error_rate == 1.0


def test_regression_gate_failures():
    from sentinel_ai.evaluation.schemas import EvalRunReport

    good_case = CaseResult(
        case_id="1",
        category="healthy",
        passed=True,
        abstained=False,
        expected_abstention=False,
        finding_recall=1.0,
        forbidden_claim_count=0,
        tool_call_correctness=1.0,
        latency_ms=10.0,
    )
    bad_case = CaseResult(
        case_id="1",
        category="healthy",
        passed=False,
        abstained=False,
        expected_abstention=False,
        finding_recall=0.0,
        forbidden_claim_count=1,
        tool_call_correctness=1.0,
        latency_ms=1000.0,
        error="TimeoutError",
    )
    baseline = EvalRunReport(
        variant="V3",
        dataset_version="1.0",
        dataset_hash="abc",
        model_id="m1",
        metrics=aggregate_case_results([good_case]),
        cases=[good_case],
    )
    current = EvalRunReport(
        variant="V3",
        dataset_version="1.0",
        dataset_hash="abc",
        model_id="m1",
        metrics=aggregate_case_results([bad_case]),
        cases=[bad_case],
    )
    failures = compare_against_baseline(current, baseline, RegressionThresholds())
    assert len(failures) >= 3
