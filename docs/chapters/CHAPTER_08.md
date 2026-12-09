# Chapter 8 — AI Agent Evaluation and Benchmarking

## Learning Objectives
- Golden datasets (development vs held-out splits)
- Deterministic metrics (precision, recall, F1, finding recall, abstention accuracy, latency percentiles)
- Structured LLM-as-a-judge evaluation
- Architecture ablation experiments (`V1`, `V2`, `V3`)
- Token usage tracking, cost calculation, and regression gates

## Architecture Changes
- Added `src/sentinel_ai/evaluation/` package:
  - `schemas.py`: `EvalCase`, `JudgeScore`, `TokenUsage`, `CaseResult`, `AggregateMetrics`, `EvalRunReport`, `RegressionThresholds`
  - `dataset.py`: `load_dataset`, `compute_dataset_hash`
  - `metrics.py`: `compute_percentile`, `compute_precision_recall_f1`, `compute_brier_score`, `aggregate_case_results`
  - `cost.py`: `aggregate_token_usage`, `calculate_cost_usd`
  - `judge.py`: `evaluate_with_judge`
  - `runner.py`: `evaluate_case`, `run_evaluation`, `compare_against_baseline`
- Added 32 synthetic evaluation cases in `evals/dev_dataset.json` (20 cases) and `evals/held_out_dataset.json` (12 cases).

## Limitations
- Paid live-LLM benchmark runs were not executed (deterministic mocked tests only); no benchmark numbers are fabricated.
- Calibration (`compute_brier_score`) is implemented but requires labelled outcomes and a confidence estimator.
