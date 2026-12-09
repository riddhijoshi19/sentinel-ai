import math

from sentinel_ai.evaluation.schemas import AggregateMetrics, CaseResult


def compute_percentile(values: list[float], percentile: float) -> float:
    """Compute linear-interpolated percentile (0-100) for a list of floats."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    k = (len(ordered) - 1) * (percentile / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return ordered[int(k)]
    return ordered[f] * (c - k) + ordered[c] * (k - f)


def compute_precision_recall_f1(
    tp: int, fp: int, fn: int
) -> tuple[float, float, float]:
    """Compute precision, recall, and F1 score with zero-division guards."""
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    return precision, recall, f1


def compute_brier_score(
    probabilities: list[float], outcomes: list[int]
) -> float | None:
    """Compute Brier score for calibrated probability predictions."""
    if not probabilities or len(probabilities) != len(outcomes):
        return None
    return sum(
        (p - y) ** 2 for p, y in zip(probabilities, outcomes, strict=True)
    ) / len(probabilities)


def aggregate_case_results(cases: list[CaseResult]) -> AggregateMetrics:
    """Aggregate per-case results into overall benchmark metrics."""
    total = len(cases)
    if total == 0:
        return AggregateMetrics(
            total_cases=0,
            pass_rate=0.0,
            precision=0.0,
            recall=0.0,
            f1_score=0.0,
            finding_recall=0.0,
            forbidden_claim_count=0,
            abstention_accuracy=0.0,
            execution_error_rate=0.0,
            tool_call_correctness=0.0,
            p50_latency_ms=0.0,
            p95_latency_ms=0.0,
            p99_latency_ms=0.0,
        )

    passed_count = sum(1 for c in cases if c.passed)
    error_count = sum(1 for c in cases if c.error is not None)
    abstention_correct = sum(
        1 for c in cases if c.abstained == c.expected_abstention
    )
    answered = [c for c in cases if not c.abstained]
    avg_finding_recall = (
        sum(c.finding_recall for c in answered) / len(answered) if answered else 0.0
    )
    total_forbidden = sum(c.forbidden_claim_count for c in cases)
    avg_tool_correctness = sum(c.tool_call_correctness for c in cases) / total

    tp = sum(1 for c in cases if c.passed and not c.expected_abstention)
    fp = sum(1 for c in cases if not c.passed and not c.abstained)
    fn = sum(1 for c in cases if c.abstained and not c.expected_abstention)
    precision, recall, f1 = compute_precision_recall_f1(tp, fp, fn)

    latencies = [c.latency_ms for c in cases]
    costs = [c.estimated_cost_usd for c in cases if c.estimated_cost_usd is not None]
    total_cost = sum(costs) if costs else None

    return AggregateMetrics(
        total_cases=total,
        pass_rate=passed_count / total,
        precision=precision,
        recall=recall,
        f1_score=f1,
        finding_recall=avg_finding_recall,
        forbidden_claim_count=total_forbidden,
        abstention_accuracy=abstention_correct / total,
        execution_error_rate=error_count / total,
        tool_call_correctness=avg_tool_correctness,
        p50_latency_ms=compute_percentile(latencies, 50.0),
        p95_latency_ms=compute_percentile(latencies, 95.0),
        p99_latency_ms=compute_percentile(latencies, 99.0),
        total_cost_usd=total_cost,
    )
