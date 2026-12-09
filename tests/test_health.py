from fastapi.testclient import TestClient

from sentinel_ai.main import create_app


def test_liveness_returns_success():

    with TestClient(create_app()) as client:
        response = client.get("/health/live")

        assert response.status_code == 200

        assert response.json() == {
            "status": "ok",
            "service": "Sentinel AI",
            "version": "0.1.0",
        }
