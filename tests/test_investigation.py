from unittest.mock import AsyncMock, Mock

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool

from sentinel_ai.agents.graph import build_autonomous_graph
from sentinel_ai.schemas.incident import (
    IncidentCategory,
    IncidentRequest,
    Severity,
    TriageResult,
)


def make_agent_model() -> Mock:
    model = Mock(spec=BaseChatModel)

    triage_model = Mock()

    triage_model.ainvoke = AsyncMock(
        return_value=TriageResult(
            severity=Severity.HIGH,
            category=IncidentCategory.UNKNOWN,
            summary="Payment requests are failing.",
            affected_components=["payment-service"],
            missing_information=["Metrics"],
            investigation_required=True,
        )
    )

    model.with_structured_output.return_value = triage_model

    return model


def make_initial_state():
    return {
        "incident_id": "test-incident",
        "incident": IncidentRequest(
            service="payment-service",
            description="Payment requests are failing.",
        ),
        "messages": [],
        "agent_steps": 0,
    }


@pytest.mark.asyncio
async def test_agent_executes_requested_tool():

    execution_count = 0

    @tool
    def get_test_metric() -> str:
        """Retrieve a controlled test metric."""
        nonlocal execution_count

        execution_count += 1

        return "Error rate: 100%"

    model = make_agent_model()

    bound_model = Mock()

    bound_model.ainvoke = AsyncMock(
        side_effect=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "get_test_metric",
                        "args": {},
                        "id": "call_1",
                        "type": "tool_call",
                    }
                ],
            ),
            AIMessage(content="The error rate is elevated."),
        ]
    )

    model.bind_tools.return_value = bound_model

    graph = build_autonomous_graph(
        model=model,
        tools=[get_test_metric],
        max_steps=5,
    )

    result = await graph.ainvoke(make_initial_state())

    assert execution_count == 1

    assert result["agent_steps"] == 2

    assert result["termination_reason"] == "model_finished"

    observations = [
        message for message in result["messages"] if isinstance(message, ToolMessage)
    ]

    assert len(observations) == 1

    assert observations[0].tool_call_id == "call_1"

    assert "100%" in observations[0].content


@pytest.mark.asyncio
async def test_agent_respects_step_budget():

    @tool
    def get_test_metric() -> str:
        """Retrieve a controlled test metric."""
        return "Error rate: 100%"

    model = make_agent_model()

    bound_model = Mock()

    bound_model.ainvoke = AsyncMock(
        return_value=AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_test_metric",
                    "args": {},
                    "id": "call_1",
                    "type": "tool_call",
                }
            ],
        )
    )

    model.bind_tools.return_value = bound_model

    graph = build_autonomous_graph(
        model=model,
        tools=[get_test_metric],
        max_steps=1,
    )

    result = await graph.ainvoke(make_initial_state())

    assert result["agent_steps"] == 1

    assert result["termination_reason"] == "budget_exhausted"

    assert not any(isinstance(message, ToolMessage) for message in result["messages"])
