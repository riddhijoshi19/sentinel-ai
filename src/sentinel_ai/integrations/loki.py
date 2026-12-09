import re
import time

import httpx

from sentinel_ai.schemas.evidence import (
    LogEvidence,
)


TRACE_ID_PATTERN = re.compile(
    r"^[0-9a-f]{32}$"
)


class LokiClient:

    def __init__(
        self,
        base_url: str,
        timeout: float = 5.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def get_trace_logs(
        self,
        trace_id: str,
    ) -> list[LogEvidence]:

        if not TRACE_ID_PATTERN.fullmatch(
            trace_id
        ):
            raise ValueError("Invalid trace ID")

        query = (
            '{service_name="payment-service"}'
            f' | trace_id="{trace_id}"'
        )

        end = time.time_ns()
        start = end - 60 * 60 * 1_000_000_000

        async with httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=False,
        ) as client:

            response = await client.get(
                f"{self.base_url}/loki/api/v1/query_range",
                params={
                    "query": query,
                    "start": str(start),
                    "end": str(end),
                    "limit": 30,
                    "direction": "backward",
                },
            )

            response.raise_for_status()

        payload = response.json()

        if payload.get("status") != "success":
            raise RuntimeError("Log query failed")

        evidence = []

        for stream in payload.get(
            "data", {}
        ).get("result", []):

            for value in stream.get("values", []):

                timestamp, message = value[:2]

                evidence.append(
                    LogEvidence(
                        timestamp_ns=int(timestamp),
                        trace_id=trace_id,
                        service="payment-service",
                        message=message[:1000],
                    )
                )

        return evidence[:30]