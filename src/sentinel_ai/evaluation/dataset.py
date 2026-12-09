import hashlib
import json
from pathlib import Path

from sentinel_ai.evaluation.schemas import EvalCase


def load_dataset(path: Path) -> list[EvalCase]:
    """Load and validate an evaluation dataset JSON file, rejecting duplicate case IDs."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise TypeError("Dataset JSON must be a list of evaluation cases.")

    cases: list[EvalCase] = []
    seen_ids: set[str] = set()
    for item in raw:
        case = EvalCase.model_validate(item)
        if case.case_id in seen_ids:
            raise ValueError(f"Duplicate case_id in dataset: {case.case_id}")
        seen_ids.add(case.case_id)
        cases.append(case)
    return cases


def compute_dataset_hash(cases: list[EvalCase]) -> str:
    """Compute a deterministic SHA-256 hash of the dataset."""
    canonical = json.dumps(
        [c.model_dump(mode="json") for c in cases],
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
