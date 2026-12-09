import asyncio

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import (
    MultiServerMCPClient,
)


EXPECTED_TOOL_ARGUMENTS = {
    "get_payment_error_rate": {},
    "get_payment_latency": {},
    "get_payment_dependency_failures": {},
    "get_failed_payment_traces": {},
    "get_payment_trace_logs": {
        "trace_id": "string",
    },
    "get_recent_repository_changes": {},
}


CUSTOM_TOOL_ARGUMENTS = {"get_service_error_rate": {"minutes": "integer"}}


def validate_observability_tools(
    tools: list[BaseTool],
    expected_tools: dict[str, dict[str, str]] | None = None,
) -> list[BaseTool]:

    expected_tools = EXPECTED_TOOL_ARGUMENTS if expected_tools is None else expected_tools
    names = [
        tool.name for tool in tools
    ]

    if len(names) != len(set(names)):
        raise ValueError(
            "Duplicate MCP tool names"
        )

    approved = [
        tool
        for tool in tools
        if tool.name in expected_tools
    ]

    approved_names = {
        tool.name for tool in approved
    }

    if approved_names != set(
        expected_tools
    ):
        raise RuntimeError(
            "Required MCP tools are missing"
        )

    for tool in approved:

        expected = expected_tools[
            tool.name
        ]

        actual = {
            name: schema.get("type")
            for name, schema in tool.args.items()
        }

        if actual != expected:
            raise ValueError(
                f"Unexpected schema for {tool.name}"
            )

    return approved


async def load_observability_tools(
    url: str,
    timeout: float,
    custom: bool = False,
) -> list[BaseTool]:

    client = MultiServerMCPClient(
        {
            "observability": {
                "transport": "streamable_http",
                "url": url,
            }
        }
    )

    async with asyncio.timeout(timeout):
        discovered_tools = await client.get_tools(
            server_name="observability"
        )

    return validate_observability_tools(
        discovered_tools, CUSTOM_TOOL_ARGUMENTS if custom else None
    )