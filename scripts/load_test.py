"""Smoke load test for Sentinel AI API endpoints."""

import asyncio
import time

import httpx


async def main() -> None:
    base_url = "http://127.0.0.1:8000"
    latencies: list[float] = []
    async with httpx.AsyncClient(base_url=base_url, timeout=10.0) as client:
        for _ in range(20):
            start = time.perf_counter()
            resp = await client.get("/openapi.json")
            latencies.append((time.perf_counter() - start) * 1000.0)
            resp.raise_for_status()

    latencies.sort()
    p50 = latencies[len(latencies) // 2]
    p95 = latencies[int(len(latencies) * 0.95)]
    print(f"Completed 20 /health requests: p50={p50:.2f}ms p95={p95:.2f}ms")


if __name__ == "__main__":
    asyncio.run(main())
