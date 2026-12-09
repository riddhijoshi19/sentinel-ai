from typing import Annotated, NotRequired, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from sentinel_ai.schemas.grounding import (
    GroundingResult,
    InvestigationReport,
    TrustedEvidenceRecord,
)
from sentinel_ai.schemas.incident import (
    IncidentRequest,
    TriageResult,
)


class InvestigationState(TypedDict):
    incident_id: str
    incident: IncidentRequest
    triage: NotRequired[TriageResult]
    messages: NotRequired[Annotated[list[AnyMessage], add_messages]]
    agent_steps: NotRequired[int]
    termination_reason: NotRequired[str]
    evidence_registry: NotRequired[list[TrustedEvidenceRecord]]
    candidate_report: NotRequired[InvestigationReport | None]
    grounding_result: NotRequired[GroundingResult]
    verification_attempts: NotRequired[int]
    verification_feedback: NotRequired[list[str]]
