from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel

from sentinel_ai.agents.graph import build_investigation_graph
from sentinel_ai.api.incidents import get_chat_model
from sentinel_ai.main import create_app
from sentinel_ai.schemas.incident import (
    IncidentRequest,
    TriageResult,
)


def make_mock_model() -> Mock:
    result = TriageResult(
        severity="high",
        category="application",
        summary="Payment requests are failing.",
        affected_components=["payment-service"],
        missing_information=["Application logs"],
        investigation_required=True,
    )

    structured_model = Mock()

    structured_model.ainvoke = AsyncMock(return_value=result)

    model = Mock(spec=BaseChatModel)

    model.with_structured_output.return_value = structured_model

    return model


@pytest.mark.asyncio
async def test_triage_graph():
    model = make_mock_model()

    graph = build_investigation_graph(model)

    result = await graph.ainvoke(
        {
            "incident_id": "test-incident",
            "incident": IncidentRequest(
                service="payment-service",
                description="Payment requests are failing.",
            ),
        }
    )

    assert result["incident_id"] == "test-incident"
    assert result["triage"].severity == "high"
    assert result["triage"].investigation_required

    model.with_structured_output.assert_called_once_with(TriageResult)

    model.with_structured_output.return_value.ainvoke.assert_awaited_once()


def test_triage_endpoint():
    app = create_app()

    app.dependency_overrides[get_chat_model] = make_mock_model

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/incidents/triage",
            json={
                "service": "payment-service",
                "description": "Payment requests are failing.",
            },
        )

    assert response.status_code == 200

    data = response.json()

    assert data["incident_id"]
    assert data["triage"]["severity"] == "high"


def test_invalid_incident_is_rejected():
    app = create_app()

    app.dependency_overrides[get_chat_model] = make_mock_model

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/incidents/triage",
            json={
                "service": "",
                "description": "bad",
            },
        )

    assert response.status_code == 422


def test_api_returns_timeout_error():
    app = create_app()

    model = make_mock_model()

    structured_model = model.with_structured_output.return_value
    structured_model.ainvoke.side_effect = TimeoutError("Model request timed out")
    app.dependency_overrides[get_chat_model] = lambda: model

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/incidents/triage",
            json={
                "service": "payment-service",
                "description": "Payment requests are failing",
            },
        )

    assert response.status_code == 504
    assert response.json() == {"detail": "Incident triage timed out."}
