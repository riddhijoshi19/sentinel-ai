from unittest.mock import AsyncMock, Mock

import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from sentinel_ai.agents.graph import build_autonomous_graph
from sentinel_ai.schemas.incident import (
    IncidentCategory,
    IncidentRequest,
    Severity,
    TriageResult,
)


@pytest.mark.asyncio
async def test_checkpoint_interrupt_and_resume_with_in_memory_saver():
    @tool
    def get_metric() -> str:
        """Get metric."""
        return "error_rate=0.5"

    model = Mock()
    bound = Mock()
    bound.ainvoke = AsyncMock(return_value=AIMessage(content="Done"))
    model.bind_tools.return_value = bound

    structured = Mock()
    structured.ainvoke = AsyncMock(
        return_value=TriageResult(
            category=next(iter(IncidentCategory)),
            severity=Severity.HIGH,
            summary="Payments failing",
            affected_components=["payment-service"],
            missing_information=[],
            investigation_required=True,
        )
    )
    model.with_structured_output.return_value = structured

    saver = InMemorySaver()
    graph = build_autonomous_graph(
        model=model,
        tools=[get_metric],
        max_steps=3,
        checkpointer=saver,
        enable_human_review=True,
    )

    config = {"configurable": {"thread_id": "thread-1"}}
    await graph.ainvoke(
        {
            "incident_id": "inc-1",
            "incident": IncidentRequest(
                service="payment-service",
                description="Payments failing",
            ),
            "messages": [],
            "agent_steps": 0,
        },
        config=config,
    )

    state = await graph.aget_state(config)
    assert state.next == ("human_review",)

    resumed = await graph.ainvoke(
        Command(resume={"decision": "approved"}),
        config=config,
    )
    assert resumed["termination_reason"] == "reviewed_approved"
