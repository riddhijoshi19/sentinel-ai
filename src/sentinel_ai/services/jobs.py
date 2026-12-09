from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from sentinel_ai.schemas.grounding import GroundingResult, TrustedEvidenceRecord
from sentinel_ai.schemas.incident import TriageResult
from sentinel_ai.schemas.investigation import EvidenceRecord

JobStatus = Literal[
    "queued",
    "running",
    "completed",
    "failed",
    "cancelled",
]


class InvestigationEvent(BaseModel):
    event_id: str
    incident_id: str
    event_type: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, Any] = Field(default_factory=dict)


class InvestigationJob(BaseModel):
    incident_id: str
    owner_id: str
    service: str
    description: str
    target_id: Literal["demo", "custom"] = "demo"
    status: JobStatus = "queued"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    triage: TriageResult | None = None
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    evidence_registry: list[TrustedEvidenceRecord] = Field(default_factory=list)
    grounding: GroundingResult | None = None
    conclusion: str | None = None
    agent_steps: int = 0
    error_message: str | None = None
    events: list[InvestigationEvent] = Field(default_factory=list)


class JobStore:
    """Process-local job store with terminal-state protection and event replay."""

    def __init__(self) -> None:
        self._jobs: dict[str, InvestigationJob] = {}

    def create(self, job: InvestigationJob) -> InvestigationJob:
        self._jobs[job.incident_id] = job
        self.append_event(
            job.incident_id, "investigation_queued", {"service": job.service}
        )
        return job

    def get(self, incident_id: str) -> InvestigationJob | None:
        return self._jobs.get(incident_id)

    def list_jobs(self, owner_id: str | None = None) -> list[InvestigationJob]:
        jobs = list(self._jobs.values())
        if owner_id is not None:
            jobs = [j for j in jobs if j.owner_id == owner_id]
        return sorted(jobs, key=lambda j: j.created_at, reverse=True)

    def append_event(
        self,
        incident_id: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
    ) -> InvestigationEvent | None:
        job = self._jobs.get(incident_id)
        if job is None:
            return None
        event = InvestigationEvent(
            event_id=f"{incident_id}:{len(job.events) + 1}",
            incident_id=incident_id,
            event_type=event_type,
            payload=payload or {},
        )
        job.events.append(event)
        job.updated_at = datetime.now(UTC)
        return event

    def transition_status(self, incident_id: str, new_status: JobStatus) -> bool:
        job = self._jobs.get(incident_id)
        if job is None:
            return False
        if job.status in ("completed", "failed", "cancelled"):
            return False
        job.status = new_status
        job.updated_at = datetime.now(UTC)
        return True


_default_job_store = JobStore()


def get_job_store() -> JobStore:
    return _default_job_store
