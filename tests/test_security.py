from fastapi.testclient import TestClient

from sentinel_ai.main import app


def test_security_headers_and_health():
    client = TestClient(app)
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_unauthenticated_access_blocked():
    client = TestClient(app)
    resp = client.post(
        "/api/v1/incidents/jobs",
        json={"service": "payment-service", "description": "test"},
    )
    assert resp.status_code == 401
