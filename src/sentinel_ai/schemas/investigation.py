from typing import Literal

from pydantic import BaseModel

from sentinel_ai.schemas.grounding import GroundingResult
from sentinel_ai.schemas.incident import TriageResult


class EvidenceRecord(BaseModel):
    tool_name: str
    tool_call_id: str
    observation: str
    status: str


class InvestigationResponse(BaseModel):
    incident_id: str
    triage: TriageResult

    status: Literal[
        "model_finished",
        "budget_exhausted",
    ]

    conclusion: str | None
    evidence: list[EvidenceRecord]
    agent_steps: int
    grounding: GroundingResult | None = None
