from unittest.mock import AsyncMock, Mock

import pytest

from sentinel_ai.integrations.prometheus import (
    PrometheusClient,
    PrometheusSample,
)
from sentinel_ai.tools.diagnostics import (
    build_diagnostic_tools,
)


@pytest.mark.asyncio
async def test_error_rate_tool():
    prometheus = Mock(spec=PrometheusClient)

    prometheus.query = AsyncMock(
        return_value=[
            PrometheusSample(
                metric={},
                value=(1700000000.0, "100"),
            )
        ]
    )

    tools = build_diagnostic_tools(prometheus)

    error_rate_tool = next(
        tool for tool in tools if tool.name == "get_payment_error_rate"
    )

    result = await error_rate_tool.ainvoke({})

    assert "prometheus" in result
    assert "100" in result

    prometheus.query.assert_awaited_once()
