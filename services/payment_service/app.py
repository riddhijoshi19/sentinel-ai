import asyncio
import os
import time
import logging
from opentelemetry import trace
from contextlib import asynccontextmanager
from opentelemetry.trace import Status, StatusCode

if __package__:
    from sentinel_ai.core.telemetry import configure_telemetry
else:
    from telemetry import configure_telemetry

from fastapi import FastAPI, HTTPException
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Histogram,
    generate_latest,
)
from starlette.responses import Response

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        telemetry.shutdown()


app = FastAPI(title="Sentinel Payment Lab", lifespan=lifespan)

FAILURE_MODE = os.getenv("FAILURE_MODE", "healthy")

REQUEST_COUNT = Counter(
    "payment_requests_total",
    "Total payment requests",
    ["status"],
)

REQUEST_DURATION = Histogram(
    "payment_request_duration_seconds",
    "Payment request duration",
)

DEPENDENCY_FAILURES = Counter(
    "payment_dependency_failures_total",
    "Payment dependency failures",
    ["dependency"],
)

REQUEST_COUNT.labels(status="200")
REQUEST_COUNT.labels(status="500")
DEPENDENCY_FAILURES.labels(dependency="database")


@app.post("/payments")
async def process_payment():
    started = time.perf_counter()
    status = "500"

    try:
        if FAILURE_MODE == "database_timeout":
            await asyncio.sleep(2)

            DEPENDENCY_FAILURES.labels(dependency="database").inc()

            raise HTTPException(
                status_code=500,
                detail="Database operation timed out",
            )

        await asyncio.sleep(0.05)

        status = "200"

        return {"status": "payment_processed"}

    finally:
        REQUEST_COUNT.labels(status=status).inc()

        REQUEST_DURATION.observe(time.perf_counter() - started)


@app.get("/metrics")
def metrics():
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )


@app.get("/health")
def health():
    return {"status": "ok"}

telemetry = configure_telemetry(
    app=app,
    service_name="payment-service",
    otlp_endpoint=os.getenv(
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "http://127.0.0.1:4318",
    ),
    logger_name="payment_service",
)

tracer = trace.get_tracer(__name__)

logger = logging.getLogger(
    "payment_service"
)
