import asyncio
import json
from typing import Annotated
from uuid import uuid4

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    ToolMessage,
)
from pydantic import BaseModel

from sentinel_ai.agents.graph import (
    build_autonomous_graph,
    build_investigation_graph,
)
from sentinel_ai.core.config import Settings, get_settings
from sentinel_ai.core.security import (
    AuthenticatedUser,
    get_current_user,
)
from sentinel_ai.integrations.mcp_client import (
    load_observability_tools,
)
from sentinel_ai.llm.provider import create_chat_model
from sentinel_ai.schemas.incident import (
    IncidentRequest,
    InvestigationJobRequest,
    TriageResult,
)
from sentinel_ai.schemas.investigation import (
    EvidenceRecord,
    InvestigationResponse,
)
from sentinel_ai.services.jobs import (
    InvestigationJob,
    JobStatus,
    JobStore,
    get_job_store,
)

logger = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/api/v1/incidents",
    tags=["Incidents"],
)


class TriageResponse(BaseModel):
    incident_id: str
    triage: TriageResult


def get_chat_model(
    settings: Annotated[
        Settings,
        Depends(get_settings),
    ],
) -> BaseChatModel:
    try:
        return create_chat_model(settings)
    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail="Model provider is not configured.",
        ) from error


@router.post(
    "/triage",
    response_model=TriageResponse,
)
async def triage_incident(
    incident: IncidentRequest,
    model: Annotated[
        BaseChatModel,
        Depends(get_chat_model),
    ],
    settings: Annotated[
        Settings,
        Depends(get_settings),
    ],
) -> TriageResponse:
    incident_id = str(uuid4())

    try:
        graph = build_investigation_graph(model)

        async with asyncio.timeout(settings.request_timeout_seconds):
            result = await graph.ainvoke(
                {
                    "incident_id": incident_id,
                    "incident": incident,
                }
            )

        return TriageResponse(
            incident_id=incident_id,
            triage=TriageResult.model_validate(result["triage"]),
        )

    except TimeoutError as error:
        logger.warning(
            "incident_triage_timeout",
            incident_id=incident_id,
        )

        raise HTTPException(
            status_code=504,
            detail="Incident triage timed out.",
        ) from error

    except Exception as error:
        logger.error(
            "incident_triage_failed",
            incident_id=incident_id,
            error_type=type(error).__name__,
        )

        raise HTTPException(
            status_code=502,
            detail="Incident triage failed.",
        ) from error


@router.post(
    "/investigate",
    response_model=InvestigationResponse,
)
async def investigate_incident(
    incident: IncidentRequest,
    model: Annotated[
        BaseChatModel,
        Depends(get_chat_model),
    ],
    settings: Annotated[
        Settings,
        Depends(get_settings),
    ],
) -> InvestigationResponse:

    if incident.service != "payment-service":
        raise HTTPException(
            status_code=400,
            detail="Service is not registered.",
        )

    incident_id = str(uuid4())

    try:
        async with asyncio.timeout(settings.request_timeout_seconds):
            tools = await load_observability_tools(
                url=settings.observability_mcp_url,
                timeout=settings.mcp_timeout_seconds,
            )

            graph = build_autonomous_graph(
                model=model,
                tools=tools,
                max_steps=settings.max_agent_steps,
                enable_verification=True,
            )

            result = await graph.ainvoke(
                {
                    "incident_id": incident_id,
                    "incident": incident,
                    "messages": [],
                    "agent_steps": 0,
                },
                config={"recursion_limit": (2 * settings.max_agent_steps + 15)},
            )

        evidence = [
            EvidenceRecord(
                tool_name=message.name or "unknown",
                tool_call_id=message.tool_call_id,
                observation=str(message.content),
                status=message.status,
            )
            for message in result["messages"]
            if isinstance(message, ToolMessage)
        ]

        last_message = result["messages"][-1]

        conclusion = None

        if result["termination_reason"] == "model_finished" and isinstance(
            last_message, AIMessage
        ):
            conclusion = str(last_message.content)

        grounding = result.get("grounding_result")
        if grounding is not None:
            conclusion = grounding.factual_summary

        return InvestigationResponse(
            incident_id=incident_id,
            triage=result["triage"],
            status=result["termination_reason"],
            conclusion=conclusion,
            evidence=evidence,
            agent_steps=result["agent_steps"],
            grounding=grounding,
        )

    except TimeoutError as error:
        logger.warning(
            "investigation_timeout",
            incident_id=incident_id,
        )

        raise HTTPException(
            status_code=504,
            detail="Investigation timed out.",
        ) from error

    except Exception as error:
        logger.error(
            "investigation_failed",
            incident_id=incident_id,
            error_type=type(error).__name__,
        )

        raise HTTPException(
            status_code=502,
            detail="Investigation failed.",
        ) from error


class JobAcceptedResponse(BaseModel):
    incident_id: str
    status: JobStatus


class JobStatusResponse(BaseModel):
    incident_id: str
    status: JobStatus


def _authorize_job_access(job: InvestigationJob, user: AuthenticatedUser) -> None:
    if job.owner_id != user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this investigation.",
        )


_background_tasks: set[asyncio.Task[None]] = set()


async def _execute_investigation_job(
    incident_id: str,
    settings: Settings,
    store: JobStore,
) -> None:
    await asyncio.sleep(0.05)
    job = store.get(incident_id)
    if job is None or job.status != "queued":
        return

    if not store.transition_status(incident_id, "running"):
        return
    store.append_event(incident_id, "investigation_started", {"service": job.service})

    try:
        model = create_chat_model(settings)
        async with asyncio.timeout(settings.request_timeout_seconds):
            if job.target_id == "custom":
                if settings.custom_mcp_url is None:
                    raise RuntimeError(
                        "Custom monitoring connection is not configured."
                    )
                tools = await load_observability_tools(
                    url=settings.custom_mcp_url,
                    timeout=settings.mcp_timeout_seconds,
                    custom=True,
                )
            else:
                tools = await load_observability_tools(
                    url=settings.observability_mcp_url,
                    timeout=settings.mcp_timeout_seconds,
                )
            store.append_event(
                incident_id,
                "tools_discovered",
                {"tools": [t.name for t in tools]},
            )
            graph = build_autonomous_graph(
                model=model,
                tools=tools,
                max_steps=settings.max_agent_steps,
                enable_verification=True,
            )
            result = await graph.ainvoke(
                {
                    "incident_id": incident_id,
                    "incident": IncidentRequest(
                        service=job.service,
                        description=job.description,
                    ),
                    "messages": [],
                    "agent_steps": 0,
                },
                config={"recursion_limit": 2 * settings.max_agent_steps + 15},
            )

        job = store.get(incident_id)
        if job is None or job.status == "cancelled":
            return

        job.triage = result.get("triage")
        if job.triage is not None:
            store.append_event(
                incident_id,
                "triage_completed",
                {
                    "severity": job.triage.severity.value,
                    "category": job.triage.category.value,
                },
            )

        job.evidence = [
            EvidenceRecord(
                tool_name=message.name or "unknown",
                tool_call_id=message.tool_call_id,
                observation=str(message.content),
                status=message.status,
            )
            for message in result.get("messages", [])
            if isinstance(message, ToolMessage)
        ]
        for ev in job.evidence:
            store.append_event(
                incident_id,
                "tool_completed",
                {"tool_name": ev.tool_name, "status": ev.status},
            )

        job.evidence_registry = result.get("evidence_registry", [])
        job.agent_steps = result.get("agent_steps", 0)
        job.grounding = result.get("grounding_result")
        if job.grounding is not None:
            job.conclusion = job.grounding.factual_summary
            store.append_event(
                incident_id,
                "verification_completed",
                {
                    "grounding_status": job.grounding.status,
                    "attempts": job.grounding.attempts,
                },
            )

        store.transition_status(incident_id, "completed")
        store.append_event(incident_id, "investigation_completed", {})
    except Exception as error:  # noqa: BLE001
        job = store.get(incident_id)
        if job is not None and job.status != "cancelled":
            job.error_message = (
                "The investigation could not complete. Check the model and monitoring setup."
                if job.target_id == "custom"
                else f"Investigation failed ({type(error).__name__}). Check the backend configuration."
            )
            store.transition_status(incident_id, "failed")
            store.append_event(
                incident_id,
                "investigation_failed",
                {"error": job.error_message},
            )


@router.get("", response_model=list[InvestigationJob])
async def list_investigation_jobs(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    store: Annotated[JobStore, Depends(get_job_store)],
) -> list[InvestigationJob]:
    return store.list_jobs(owner_id=user.user_id)


@router.get("/targets")
async def list_targets(
    _user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict:
    targets = [
        {
            "id": "demo",
            "label": "Payment demo",
            "service": "payment-service",
            "signals": ["Metrics", "Logs", "Traces"],
        }
    ]
    if settings.custom_mcp_url:
        targets.append(
            {
                "id": "custom",
                "label": "Connected service",
                "service": settings.custom_service,
                "signals": ["Metrics"],
            }
        )
    return {"targets": targets}


@router.post(
    "/jobs",
    response_model=JobAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_investigation_job(
    incident: InvestigationJobRequest,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    store: Annotated[JobStore, Depends(get_job_store)],
) -> JobAcceptedResponse:
    if incident.target_id == "custom":
        if not settings.custom_mcp_url or incident.service != settings.custom_service:
            raise HTTPException(
                status_code=400,
                detail="Custom target is not configured for this service.",
            )
    elif incident.service != "payment-service":
        raise HTTPException(status_code=400, detail="Service is not registered.")
    incident_id = str(uuid4())
    job = InvestigationJob(
        incident_id=incident_id,
        owner_id=user.user_id,
        target_id=incident.target_id,
        service=incident.service,
        description=incident.description,
    )
    store.create(job)
    task = asyncio.create_task(_execute_investigation_job(incident_id, settings, store))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return JobAcceptedResponse(incident_id=incident_id, status=job.status)


@router.get("/{incident_id}", response_model=InvestigationJob)
async def get_investigation_job(
    incident_id: str,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    store: Annotated[JobStore, Depends(get_job_store)],
) -> InvestigationJob:
    job = store.get(incident_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    _authorize_job_access(job, user)
    return job


@router.get("/{incident_id}/status", response_model=JobStatusResponse)
async def get_investigation_status(
    incident_id: str,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    store: Annotated[JobStore, Depends(get_job_store)],
) -> JobStatusResponse:
    job = store.get(incident_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    _authorize_job_access(job, user)
    return JobStatusResponse(
        incident_id=job.incident_id,
        status=job.status,
    )


@router.get("/{incident_id}/evidence", response_model=list[EvidenceRecord])
async def get_investigation_evidence(
    incident_id: str,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    store: Annotated[JobStore, Depends(get_job_store)],
) -> list[EvidenceRecord]:
    job = store.get(incident_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    _authorize_job_access(job, user)
    return job.evidence


@router.get("/{incident_id}/events")
async def stream_investigation_events(
    incident_id: str,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    store: Annotated[JobStore, Depends(get_job_store)],
) -> StreamingResponse:
    job = store.get(incident_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    _authorize_job_access(job, user)

    async def _event_generator():
        for ev in job.events:
            data = json.dumps(ev.model_dump(mode="json"))
            yield f"id: {ev.event_id}\nevent: {ev.event_type}\ndata: {data}\n\n"
        yield ": heartbeat\n\n"

    return StreamingResponse(_event_generator(), media_type="text/event-stream")


@router.post("/{incident_id}/cancel", response_model=JobStatusResponse)
async def cancel_investigation(
    incident_id: str,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    store: Annotated[JobStore, Depends(get_job_store)],
) -> JobStatusResponse:
    job = store.get(incident_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    _authorize_job_access(job, user)
    if not store.transition_status(incident_id, "cancelled"):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot cancel investigation in status '{job.status}'.",
        )
    store.append_event(
        incident_id, "investigation_cancelled", {"cancelled_by": user.user_id}
    )
    return JobStatusResponse(
        incident_id=job.incident_id,
        status=job.status,
    )
