import time

import httpx

from sentinel_ai.schemas.evidence import (
    SpanEvidence,
    TraceEvidence,
)


class JaegerClient:

    def __init__(
        self,
        base_url: str,
        timeout: float = 5.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def get_failed_traces(
        self,
        service: str = "payment-service",
        lookback_minutes: int = 15,
        limit: int = 5,
    ) -> list[TraceEvidence]:

        if service != "payment-service":
            raise ValueError("Unknown service")

        if not 1 <= lookback_minutes <= 60:
            raise ValueError("Invalid lookback")

        if not 1 <= limit <= 20:
            raise ValueError("Invalid limit")

        end = time.time_ns() // 1000

        start = (
            end
            - lookback_minutes * 60 * 1_000_000
        )

        params = {
            "service": service,
            "start": start,
            "end": end,
            "limit": limit,
            "tags": '{"error":"true"}',
        }

        async with httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=False,
        ) as client:

            response = await client.get(
                f"{self.base_url}/api/traces",
                params=params,
            )

            response.raise_for_status()

        payload = response.json()

        evidence = []

        for item in payload.get("data", []):

            spans = []

            for span in item.get("spans", []):

                tags = {
                    tag["key"]: tag["value"]
                    for tag in span.get("tags", [])
                }

                failed = (
                    tags.get("error") is True
                    or str(
                        tags.get("error")
                    ).lower() == "true"
                    or tags.get(
                        "otel.status_code"
                    ) == "ERROR"
                )

                if not failed:
                    continue

                spans.append(
                    SpanEvidence(
                        span_id=span["spanID"],
                        operation=span[
                            "operationName"
                        ],
                        duration_ms=(
                            span["duration"] / 1000
                        ),
                        failed=True,
                    )
                )

            if spans:
                evidence.append(
                    TraceEvidence(
                        trace_id=item["traceID"],
                        service=service,
                        spans=spans[:20],
                    )
                )

        return evidence