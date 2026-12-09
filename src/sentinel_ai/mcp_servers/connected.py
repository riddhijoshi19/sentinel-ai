import os

"""Private, read-only MCP endpoint for one operator-approved Prometheus target."""

import json
import math
from urllib.parse import urlsplit

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field

from sentinel_ai.core.config import Settings, get_settings
from sentinel_ai.integrations.prometheus import PrometheusClient

mcp = FastMCP(
    "Sentinel Connected Metrics",
    host=os.getenv("SENTINEL_MCP_BIND_HOST", "127.0.0.1"),
    port=8003,
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=["127.0.0.1:8003", "localhost:8003", "connected-mcp:8003"],
        allowed_origins=[],
    ),
)


def error_rate_expression(settings: Settings, minutes: int) -> str:
    if not 1 <= minutes <= 60:
        raise ValueError("Invalid time window")
    metric = settings.custom_request_counter
    job = json.dumps(settings.custom_prometheus_job, ensure_ascii=False)
    label = settings.custom_status_label
    total = f"sum(increase({metric}{{job={job}}}[{minutes}m]))"
    errors = f'sum(increase({metric}{{job={job},{label}=~"5[0-9][0-9]"}}[{minutes}m]))'
    # Missing streams and zero total traffic are not successful zero-error readings.
    # A missing 5xx stream is zero only if a matching status-bearing stream exists.
    known = (
        f'sum(increase({metric}{{job={job},{label}=~"[1-5][0-9][0-9]"}}[{minutes}m]))'
    )
    return f"100 * (({errors} or (0 * {known})) / {total}) and ({total} > 0) and ({known} == {total})"


def configured_origin(settings: Settings) -> str:
    raw = settings.custom_prometheus_url or ""
    parsed = urlsplit(raw)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise RuntimeError("Configure a valid server-side Prometheus origin.")
    if (
        settings.custom_prometheus_token
        and settings.custom_prometheus_token.get_secret_value()
        and parsed.scheme != "https"
    ):
        raise RuntimeError("Prometheus credentials require HTTPS.")
    return raw


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def get_service_error_rate(
    minutes: int = Field(default=5, ge=1, le=60),
) -> str:
    """Check the selected service's HTTP 5xx percentage over a window in minutes."""
    settings = get_settings()
    origin = configured_origin(settings)
    token = settings.custom_prometheus_token
    client = PrometheusClient(
        origin,
        settings.tool_timeout_seconds,
        token.get_secret_value() if token and token.get_secret_value() else None,
    )
    try:
        samples = await client.query(error_rate_expression(settings, minutes))
        numbers = [float(sample.value[1]) for sample in samples[:2]]
        value = (
            numbers[0]
            if len(numbers) == 1
            and math.isfinite(numbers[0])
            and 0 <= numbers[0] <= 100
            else None
        )
    except Exception as exc:
        raise RuntimeError("Connected Prometheus evidence is unavailable.") from exc
    return json.dumps(
        {
            "source": "prometheus",
            "service": settings.custom_service,
            "window_minutes": minutes,
            "http_5xx_percent": value,
            "numeric_value": value,
            "metric_name": "http_5xx_percent",
            "unit": "percent",
            "measurement_window": f"{minutes}m",
            "status": "observed" if value is not None else "no_evidence",
        }
    )


if __name__ == "__main__":
    configured_origin(get_settings())
    mcp.run(transport="streamable-http")
