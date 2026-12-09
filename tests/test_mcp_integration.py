import os

import pytest
from mcp import ClientSession
from mcp.client.streamable_http import (
    streamablehttp_client,
)


@pytest.mark.skipif(
    os.getenv("RUN_MCP_INTEGRATION") != "1",
    reason="Requires running MCP infrastructure",
)
@pytest.mark.asyncio
async def test_real_mcp_server():

    async with streamablehttp_client(
        "http://127.0.0.1:8002/mcp"
    ) as (read, write, _):

        async with ClientSession(
            read,
            write,
        ) as session:

            await session.initialize()

            tools = await session.list_tools()

            names = {
                tool.name for tool in tools.tools
            }

            assert "get_payment_error_rate" in names

            result = await session.call_tool(
                "get_payment_error_rate",
                arguments={},
            )

            assert not result.isError
            assert result.content