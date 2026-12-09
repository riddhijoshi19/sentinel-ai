from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class SpanEvidence(BaseModel):

    span_id: str
    operation: str

    duration_ms: float = Field(
        ge=0
    )

    failed: bool


class TraceEvidence(BaseModel):

    source: Literal["jaeger"] = "jaeger"

    trace_id: str
    service: str
    spans: list[SpanEvidence]

    collected_at: datetime = Field(
        default_factory=lambda: datetime.now(
            timezone.utc
        )
    )


class LogEvidence(BaseModel):

    source: Literal["loki"] = "loki"

    timestamp_ns: int
    trace_id: str
    service: str
    message: str


class ChangeEvidence(BaseModel):

    source: Literal["github"] = "github"

    commit_sha: str
    message: str
    committed_at: datetime
    url: str