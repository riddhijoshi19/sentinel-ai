from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.tools import BaseTool, tool

from sentinel_ai.integrations.mcp_client import (
    load_observability_tools,
    validate_observability_tools,
)


def make_test_tools() -> list[BaseTool]:

    @tool
    def get_payment_error_rate() -> str:
        """Retrieve payment error rate."""
        return "100%"

    @tool
    def get_payment_latency() -> str:
        """Retrieve payment latency."""
        return "2 seconds"

    @tool
    def get_payment_dependency_failures() -> str:
        """Retrieve dependency failures."""
        return "Database failure"

    @tool
    def get_failed_payment_traces() -> str:
        """Retrieve failed traces."""
        return "trace_123"

    @tool
    def get_payment_trace_logs(trace_id: str) -> str:
        """Retrieve trace logs."""
        return f"logs for {trace_id}"

    @tool
    def get_recent_repository_changes() -> str:
        """Retrieve recent commits."""
        return "abc123"

    return [
        get_payment_error_rate,
        get_payment_latency,
        get_payment_dependency_failures,
        get_failed_payment_traces,
        get_payment_trace_logs,
        get_recent_repository_changes,
    ]


def test_rejects_unapproved_tools():

    @tool
    def delete_database() -> str:
        """An unapproved test capability."""
        return "Not executed"

    discovered = [
        *make_test_tools(),
        delete_database,
    ]

    approved = validate_observability_tools(
        discovered
    )

    names = {tool.name for tool in approved}

    assert "delete_database" not in names
    assert len(approved) == 6


def test_rejects_missing_required_tools():
    with pytest.raises(
        RuntimeError,
        match="Required MCP tools are missing",
    ):
        validate_observability_tools(
            make_test_tools()[:2]
        )


def test_rejects_duplicate_tool_names():
    tools = make_test_tools()

    with pytest.raises(
        ValueError,
        match="Duplicate MCP tool names",
    ):
        validate_observability_tools(
            [*tools, tools[0]]
        )


@pytest.mark.asyncio
async def test_loads_approved_mcp_tools():

    with patch(
        "sentinel_ai.integrations.mcp_client."
        "MultiServerMCPClient"
    ) as client_class:

        client = client_class.return_value

        client.get_tools = AsyncMock(
            return_value=make_test_tools()
        )

        tools = await load_observability_tools(
            url="http://127.0.0.1:8002/mcp",
            timeout=5.0,
        )

        assert len(tools) == 6

        client.get_tools.assert_awaited_once_with(
            server_name="observability"
        )