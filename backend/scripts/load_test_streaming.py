"""Phase 6 mock-mode load test: 50 concurrent streaming requests."""

import asyncio
import math
import statistics
import time

from httpx import ASGITransport, AsyncClient

from app.main import app


async def _single_stream(client: AsyncClient, headers: dict[str, str], idx: int) -> tuple[bool, float]:
    start = time.perf_counter()
    resp = await client.post(
        "/v1/chat/completions",
        headers=headers,
        json={
            "model": "mock-fast",
            "stream": True,
            "messages": [{"role": "user", "content": f"load-test-{idx}"}],
        },
    )
    elapsed_ms = (time.perf_counter() - start) * 1000
    return resp.status_code == 200, elapsed_ms


async def run_load_test(api_key: str, concurrency: int = 50) -> dict[str, object]:
    headers = {"Authorization": f"Bearer {api_key}"}
    t0 = time.perf_counter()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        results = await asyncio.gather(
            *[_single_stream(client, headers, i) for i in range(concurrency)]
        )
    total_s = time.perf_counter() - t0
    latencies = sorted(lat for _, lat in results)
    successes = sum(1 for ok, _ in results if ok)
    p50 = statistics.median(latencies)
    p95 = latencies[max(0, math.ceil(0.95 * len(latencies)) - 1)]
    return {
        "concurrency": concurrency,
        "successes": successes,
        "error_rate": round((concurrency - successes) / concurrency, 4),
        "total_seconds": round(total_s, 3),
        "throughput_rps": round(concurrency / total_s, 2),
        "p50_latency_ms": round(p50, 2),
        "p95_latency_ms": round(p95, 2),
    }
