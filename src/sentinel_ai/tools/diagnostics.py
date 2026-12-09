import json

from langchain_core.tools import BaseTool, tool

from sentinel_ai.integrations.prometheus import (
    PrometheusClient,
)

ERROR_RATE_QUERY = """
100 *
sum(rate(payment_requests_total{
    job="payment-service",
    status="500"
}[1m]))
/
sum(rate(payment_requests_total{
    job="payment-service"
}[1m]))
"""

LATENCY_QUERY = """
histogram_quantile(
    0.95,
    sum by (le) (
        rate(payment_request_duration_seconds_bucket{
            job="payment-service"
        }[1m])
    )
)
"""

DEPENDENCY_QUERY = """
sum by (dependency) (
    rate(payment_dependency_failures_total{
        job="payment-service"
    }[1m])
)
"""


def build_diagnostic_tools(
    prometheus: PrometheusClient,
) -> list[BaseTool]:

    async def execute_query(
        expression: str,
        unit: str,
    ) -> str:
        samples = await prometheus.query(expression)

        return json.dumps(
            {
                "source": "prometheus",
                "service": "payment-service",
                "query": expression,
                "unit": unit,
                "samples": [sample.model_dump(mode="json") for sample in samples],
            }
        )

    @tool
    async def get_payment_error_rate() -> str:
        """Retrieve the payment service HTTP 500
        error percentage over the last minute."""

        return await execute_query(
            ERROR_RATE_QUERY,
            "percent",
        )

    @tool
    async def get_payment_latency() -> str:
        """Retrieve the payment service estimated
        P95 request latency over the last minute."""

        return await execute_query(
            LATENCY_QUERY,
            "seconds",
        )

    @tool
    async def get_payment_dependency_failures() -> str:
        """Retrieve the payment service dependency
        failure rates over the last minute."""

        return await execute_query(
            DEPENDENCY_QUERY,
            "failures_per_second",
        )

    return [
        get_payment_error_rate,
        get_payment_latency,
        get_payment_dependency_failures,
    ]
