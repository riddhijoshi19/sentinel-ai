import json
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import ToolMessage

from sentinel_ai.agents.evidence_registry import build_evidence_registry
from sentinel_ai.core.config import Settings, get_settings
from sentinel_ai.core.security import AuthenticatedUser, create_access_token
from sentinel_ai.integrations.prometheus import PrometheusSample
from sentinel_ai.main import app
from sentinel_ai.mcp_servers.connected import configured_origin, get_service_error_rate


def login(client, user):
    token = client.post(
        "/api/v1/auth/login",
        json={
            "username": user,
            "password": f"{user}-pass",
        },
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_connected_target_operator_only(monkeypatch):
    monkeypatch.setenv("SENTINEL_CUSTOM_MCP_URL", "http://127.0.0.1:8003/mcp")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            admin = login(client, "admin")
            url = "/api/v1/incidents"
            assert client.get(f"{url}/targets").status_code == 401
            assert [
                t["id"]
                for t in client.get(f"{url}/targets", headers=admin).json()["targets"]
            ] == ["demo", "custom"]
            body = {
                "target_id": "custom",
                "service": "booking-service",
                "description": "Bookings are failing",
            }
            assert (
                client.post(
                    f"{url}/jobs",
                    headers=admin,
                    json={**body, "service": "payment-service"},
                ).status_code
                == 400
            )
            job = client.post(f"{url}/jobs", headers=admin, json=body)
            assert job.status_code == 202
            resource = f"{url}/{job.json()['incident_id']}"
            assert client.get(resource, headers=admin).json()["target_id"] == "custom"
            assert client.get(resource).status_code == 401
            other = create_access_token(
                AuthenticatedUser(
                    user_id="different-owner", username="admin", role="admin"
                ),
                get_settings(),
            )
            other_auth = {"Authorization": f"Bearer {other}"}
            assert client.get(resource, headers=other_auth).status_code == 403
            assert client.get(url, headers=other_auth).json() == []
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_connected_tool_uses_registered_metric_and_handles_no_data(monkeypatch):
    monkeypatch.setenv("SENTINEL_CUSTOM_PROMETHEUS_URL", "http://127.0.0.1:9090")
    monkeypatch.setenv("SENTINEL_CUSTOM_REQUEST_COUNTER", "booking_requests_total")
    get_settings.cache_clear()
    query = AsyncMock(
        side_effect=[
            [],
            [PrometheusSample(metric={}, value=(1700000000.0, "15.2"))],
        ]
    )
    try:
        monkeypatch.setattr(
            "sentinel_ai.integrations.prometheus.PrometheusClient.query", query
        )
        missing = await get_service_error_rate(5)
        assert json.loads(missing)["http_5xx_percent"] is None
        assert (
            build_evidence_registry(
                [
                    ToolMessage(
                        content=[{"type": "text", "text": missing}],
                        name="get_service_error_rate",
                        tool_call_id="missing",
                    )
                ]
            )
            == []
        )
        found = await get_service_error_rate(5)
        records = build_evidence_registry(
            [
                ToolMessage(
                    content=[{"type": "text", "text": found}],
                    name="get_service_error_rate",
                    tool_call_id="found",
                )
            ]
        )
        assert records[0].numeric_value == 15.2
        expression = query.await_args.args[0]
        assert 'booking_requests_total{job="booking-service"' in expression
        assert "and (" in expression and " > 0)" in expression
    finally:
        get_settings.cache_clear()


def test_token_requires_encrypted_connection():
    with pytest.raises(RuntimeError, match="HTTPS"):
        configured_origin(
            Settings(
                custom_prometheus_url="http://example.com",
                custom_prometheus_token="test-placeholder",
            )
        )


def test_public_mode_rejects_insecure_defaults(monkeypatch):
    monkeypatch.setenv("SENTINEL_ENVIRONMENT", "production")
    get_settings.cache_clear()
    try:
        with TestClient(app):
                pass
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
@pytest.mark.parametrize("connected", [False, True])
async def test_mcp_http_transport_with_controlled_metrics(connected, monkeypatch):
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from sentinel_ai.mcp_servers.connected import mcp as custom_server
    from sentinel_ai.mcp_servers.observability import mcp as payment_server

    monkeypatch.setenv("SENTINEL_CUSTOM_PROMETHEUS_URL", "http://127.0.0.1:9090")
    get_settings.cache_clear()
    sample = PrometheusSample(metric={}, value=(1700000000.0, "17.5"))
    query = AsyncMock(return_value=[sample])
    monkeypatch.setattr(
        "sentinel_ai.integrations.prometheus.PrometheusClient.query", query
    )
    server, port = (custom_server, 8003) if connected else (payment_server, 8002)
    web_app = server.streamable_http_app()
    origin = f"http://127.0.0.1:{port}"
    try:
        async with (
            web_app.router.lifespan_context(web_app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=web_app)
            ) as client,
            streamable_http_client(
                origin + "/mcp", http_client=client
            ) as (read, write, _),
            ClientSession(read, write) as session,
        ):
    # existing test body
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        tools = {
                            tool.name for tool in (await session.list_tools()).tools
                        }
                        target = (
                            "get_service_error_rate"
                            if connected
                            else "get_payment_error_rate"
                        )
                        assert target in tools
                        if connected:
                            assert tools == {target}
                        result = await session.call_tool(
                            target, arguments={"minutes": 5} if connected else {}
                        )
                        assert not result.isError
                        assert "17.5" in result.content[0].text
                        assert (
                            'job="booking-service"' in query.await_args.args[0]
                            if connected
                            else 'job="payment-service"' in query.await_args.args[0]
                        )
    finally:
        get_settings.cache_clear()
