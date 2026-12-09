from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Severity(StrEnum):
    UNKNOWN = "unknown"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IncidentCategory(StrEnum):
    APPLICATION = "application"
    DATABASE = "database"
    NETWORK = "network"
    INFRASTRUCTURE = "infrastructure"
    SECURITY = "security"
    UNKNOWN = "unknown"


class IncidentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service: str = Field(
        min_length=1,
        max_length=100,
    )

    description: str = Field(
        min_length=10,
        max_length=5000,
    )


class InvestigationJobRequest(IncidentRequest):
    target_id: Literal["demo", "custom"] = "demo"


class TriageResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severity: Severity
    category: IncidentCategory
    summary: str
    affected_components: list[str]
    missing_information: list[str]
    investigation_required: bool
