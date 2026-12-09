from datetime import UTC, datetime, timedelta
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import AsyncMock

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from sentinel_ai.core.config import get_settings
from sentinel_ai.core.rate_limit import BoundedTTLCache, RedisRateLimiter
from sentinel_ai.main import app
from sentinel_ai.schemas.grounding import GroundingResult


def _login(client: TestClient, username: str, password: str) -> str:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_auth_login_and_invalid_credentials():
    client = TestClient(app)
    token = _login(client, "admin", "admin-pass")
    assert isinstance(token, str) and len(token) > 10

    bad = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "wrong"},
    )
    assert bad.status_code == 401
    for user in ("investigator", "reviewer", "viewer"):
        legacy = client.post(
            "/api/v1/auth/login",
            json={"username": user, "password": f"{user}-pass"},
        )
        assert legacy.status_code == 401


def test_expired_and_invalid_signature_tokens():
    client = TestClient(app)
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": "u1",
            "username": "admin",
            "role": "admin",
            "exp": int((datetime.now(UTC) - timedelta(minutes=5)).timestamp()),
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    r1 = client.get(
        "/api/v1/incidents/nonexistent/status",
        headers={"Authorization": f"Bearer {expired}"},
    )
    assert r1.status_code == 401

    r2 = client.get(
        "/api/v1/incidents/nonexistent/status",
        headers={"Authorization": "Bearer invalid.token.sig"},
    )
    assert r2.status_code == 401


def test_job_lifecycle_report_ready_without_approval_and_can_rerun(monkeypatch):
    monkeypatch.setattr(
        "sentinel_ai.api.incidents.create_chat_model", lambda _: object()
    )
    monkeypatch.setattr(
        "sentinel_ai.api.incidents.load_observability_tools", AsyncMock(return_value=[])
    )
    graph = SimpleNamespace(
        ainvoke=AsyncMock(
            return_value={
                "grounding_result": GroundingResult(
                    factual_summary="Payment errors were reported.",
                    status="insufficient_evidence",
                ),
            }
        )
    )
    monkeypatch.setattr(
        "sentinel_ai.api.incidents.build_autonomous_graph", lambda **_: graph
    )
    root = "/api/v1/incidents"
    body = {"service": "payment-service", "description": "Payment latency spike"}
    with TestClient(app) as client:
        token = _login(client, "admin", "admin-pass")
        auth = {"Authorization": f"Bearer {token}"}
        assert client.post(f"{root}/jobs", json=body).status_code == 401
        first = client.post(f"{root}/jobs", json=body, headers=auth)
        assert first.status_code == 202
        incident_id = first.json()["incident_id"]
        resource = f"{root}/{incident_id}"
        assert first.json()["status"] == "queued"

        deadline = monotonic() + 3
        while monotonic() < deadline:
            report = client.get(resource, headers=auth).json()
            if report["status"] != "queued" and report["status"] != "running":
                break
            sleep(0.02)
        assert report["status"] == "completed"
        assert report["conclusion"] == "Payment errors were reported."
        assert "review_status" not in report
        assert (
            client.post(
                f"{resource}/review", json={"decision": "approved"}, headers=auth
            ).status_code
            == 404
        )
        sse = client.get(f"{resource}/events", headers=auth)
        assert "investigation_queued" in sse.text
        assert "investigation_completed" in sse.text
        assert "awaiting_review" not in sse.text

        rerun = client.post(f"{root}/jobs", json=body, headers=auth)
        assert rerun.status_code == 202
        next_id = rerun.json()["incident_id"]
        assert next_id != incident_id
        history = client.get(root, headers=auth).json()
        assert {incident_id, next_id} <= {job["incident_id"] for job in history}
        assert client.get(resource, headers=auth).json()["status"] == "completed"


def test_job_cancellation():
    client = TestClient(app)
    inv_token = _login(client, "admin", "admin-pass")
    r_created = client.post(
        "/api/v1/incidents/jobs",
        json={"service": "payment-service", "description": "Cancel test"},
        headers={"Authorization": f"Bearer {inv_token}"},
    )
    incident_id = r_created.json()["incident_id"]

    r_cancel = client.post(
        f"/api/v1/incidents/{incident_id}/cancel",
        headers={"Authorization": f"Bearer {inv_token}"},
    )
    assert r_cancel.status_code == 200
    assert r_cancel.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_redis_rate_limiter_and_fail_open():
    redis_mock = AsyncMock()
    redis_mock.incr = AsyncMock(side_effect=[1, 2, 3])
    limiter = RedisRateLimiter(redis_mock, limit=2, window_seconds=60)
    await limiter.check("k1")
    await limiter.check("k1")
    with pytest.raises(HTTPException) as exc:
        await limiter.check("k1")
    assert exc.value.status_code == 429

    # Fail-open on Redis connection error
    redis_mock.incr = AsyncMock(side_effect=RedisConnectionError("down"))
    await limiter.check("k1")


def test_bounded_ttl_cache():
    cache = BoundedTTLCache(max_size=2, ttl_seconds=60.0)
    cache.set(("svc", "t1", "q1", "5m"), {"err": 0.1})
    cache.set(("svc", "t1", "q2", "5m"), {"err": 0.2})
    cache.set(("svc", "t1", "q3", "5m"), {"err": 0.3})
    assert cache.get(("svc", "t1", "q1", "5m")) is None
    assert cache.get(("svc", "t1", "q3", "5m")) == {"err": 0.3}
