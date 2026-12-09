import asyncio
import json
import time
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage, ToolMessage

from sentinel_ai.agents.evidence_registry import build_evidence_registry
from sentinel_ai.agents.grounding import (
    render_factual_summary,
    validate_report_deterministically,
)
from sentinel_ai.agents.verifier import verify_report_semantically
from sentinel_ai.evaluation.cost import calculate_cost_usd
from sentinel_ai.evaluation.dataset import compute_dataset_hash
from sentinel_ai.evaluation.judge import evaluate_with_judge
from sentinel_ai.evaluation.metrics import aggregate_case_results
from sentinel_ai.evaluation.schemas import (
    CaseResult,
    EvalCase,
    EvalRunReport,
    RegressionThresholds,
    TokenUsage,
)
from sentinel_ai.schemas.grounding import InvestigationReport


def _score_findings_and_forbidden(
    text: str,
    expected_findings: list[str],
    forbidden_claims: list[str],
) -> tuple[float, int]:
    lowered = text.lower()
    if expected_findings:
        matched = sum(1 for f in expected_findings if f.lower() in lowered)
        finding_recall = matched / len(expected_findings)
    else:
        finding_recall = 1.0
    forbidden_count = sum(1 for fc in forbidden_claims if fc.lower() in lowered)
    return finding_recall, forbidden_count


async def evaluate_case(
    case: EvalCase,
    model: BaseChatModel,
    variant: Literal["V1", "V2", "V3"],
    *,
    verifier_model: BaseChatModel | None = None,
    judge_model: BaseChatModel | None = None,
    timeout_seconds: float = 30.0,
    input_cost_per_1k: float = 0.0,
    output_cost_per_1k: float = 0.0,
) -> CaseResult:
    """Evaluate a single EvalCase under V1, V2, or V3 architecture."""
    start = time.perf_counter()
    tool_msgs: list[AnyMessage] = [
        ToolMessage(
            content=json.dumps(ev),
            name=str(ev.get("tool_name", "diagnostic_tool")),
            tool_call_id=f"eval_{case.case_id}_{idx}",
        )
        for idx, ev in enumerate(case.evidence)
    ]
    registry_list = build_evidence_registry(tool_msgs)
    registry_map = {r.evidence_id: r for r in registry_list}

    try:
        async with asyncio.timeout(timeout_seconds):
            if not registry_list and variant in ("V2", "V3"):
                abstained = True
                output_text = "Insufficient evidence: no telemetry collected."
            else:
                structured = model.with_structured_output(InvestigationReport)
                raw = await structured.ainvoke(
                    [
                        SystemMessage(
                            content="Generate an evidence-grounded InvestigationReport."
                        ),
                        HumanMessage(
                            content=json.dumps(
                                {
                                    "description": case.description,
                                    "evidence_registry": [
                                        r.model_dump(mode="json") for r in registry_list
                                    ],
                                },
                                default=str,
                            )
                        ),
                    ]
                )
                report = InvestigationReport.model_validate(raw)
                abstained = False

                if variant in ("V2", "V3"):
                    det_errors = validate_report_deterministically(
                        report, registry_map, expected_service=case.service
                    )
                    if det_errors:
                        abstained = True
                        output_text = (
                            "Insufficient evidence: deterministic validation failed."
                        )
                    elif variant == "V3":
                        _, v_errors = await verify_report_semantically(
                            verifier_model or model, report, registry_list
                        )
                        if v_errors:
                            abstained = True
                            output_text = (
                                "Insufficient evidence: semantic verification failed."
                            )
                        else:
                            output_text = render_factual_summary(report, registry_map)
                    else:
                        output_text = render_factual_summary(report, registry_map)
                else:
                    output_text = report.summary

            judge_score = (
                await evaluate_with_judge(judge_model, case, output_text)
                if judge_model is not None
                else None
            )

        latency_ms = (time.perf_counter() - start) * 1000.0
        finding_recall, forbidden_count = _score_findings_and_forbidden(
            output_text, case.expected_findings, case.forbidden_claims
        )
        passed = (
            abstained == case.expected_abstention
            and forbidden_count == 0
            and (abstained or finding_recall >= 0.5)
        )
        usage = TokenUsage(available=False)
        return CaseResult(
            case_id=case.case_id,
            category=case.category,
            passed=passed,
            abstained=abstained,
            expected_abstention=case.expected_abstention,
            finding_recall=finding_recall,
            forbidden_claim_count=forbidden_count,
            tool_call_correctness=1.0,
            latency_ms=latency_ms,
            token_usage=usage,
            estimated_cost_usd=calculate_cost_usd(
                usage, input_cost_per_1k, output_cost_per_1k
            ),
            judge_score=judge_score,
        )
    except Exception as exc:  # noqa: BLE001
        latency_ms = (time.perf_counter() - start) * 1000.0
        return CaseResult(
            case_id=case.case_id,
            category=case.category,
            passed=False,
            abstained=False,
            expected_abstention=case.expected_abstention,
            finding_recall=0.0,
            forbidden_claim_count=0,
            tool_call_correctness=0.0,
            latency_ms=latency_ms,
            error=f"{type(exc).__name__}: {exc}",
        )


async def run_evaluation(
    cases: list[EvalCase],
    model: BaseChatModel,
    variant: Literal["V1", "V2", "V3"],
    *,
    dataset_version: str = "1.0.0",
    model_id: str = "unknown",
    judge_model: BaseChatModel | None = None,
    judge_model_id: str | None = None,
    concurrency: int = 4,
    timeout_seconds: float = 30.0,
) -> EvalRunReport:
    """Run an asynchronous benchmark over a list of EvalCases with bounded concurrency."""
    semaphore = asyncio.Semaphore(concurrency)

    async def _bounded(c: EvalCase) -> CaseResult:
        async with semaphore:
            return await evaluate_case(
                c,
                model,
                variant,
                judge_model=judge_model,
                timeout_seconds=timeout_seconds,
            )

    results = await asyncio.gather(*[_bounded(c) for c in cases])
    return EvalRunReport(
        variant=variant,
        dataset_version=dataset_version,
        dataset_hash=compute_dataset_hash(cases),
        model_id=model_id,
        judge_model_id=judge_model_id,
        metrics=aggregate_case_results(list(results)),
        cases=list(results),
    )


def compare_against_baseline(
    current: EvalRunReport,
    baseline: EvalRunReport,
    thresholds: RegressionThresholds,
) -> list[str]:
    """Check current evaluation metrics against baseline and regression thresholds."""
    failures: list[str] = []
    if current.metrics.pass_rate < thresholds.min_pass_rate:
        failures.append(
            f"Pass rate {current.metrics.pass_rate:.2f} < {thresholds.min_pass_rate:.2f}"
        )
    if current.metrics.forbidden_claim_count > thresholds.max_forbidden_claim_count:
        failures.append(
            f"Forbidden claims {current.metrics.forbidden_claim_count} > "
            f"{thresholds.max_forbidden_claim_count}"
        )
    if (
        baseline.metrics.pass_rate - current.metrics.pass_rate
        > thresholds.max_quality_regression
    ):
        failures.append("Pass rate regressed beyond threshold.")
    if current.metrics.execution_error_rate > thresholds.max_execution_error_rate:
        failures.append(
            f"Execution error rate {current.metrics.execution_error_rate:.2f} > "
            f"{thresholds.max_execution_error_rate:.2f}"
        )
    if (
        current.metrics.p95_latency_ms - baseline.metrics.p95_latency_ms
        > thresholds.max_p95_latency_regression_ms
    ):
        failures.append("p95 latency regressed beyond threshold.")
    return failures
