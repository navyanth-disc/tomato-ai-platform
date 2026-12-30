"""
[ZONE: tests | LAYER: load] tests/load/load_test_sse.py
Role: G2 Load Test: 50 concurrent SSE streams measuring end-to-end stream duration (including network and provider time).
Pre-Flow (Upstream): Targets live llm_gateway (:8000) /api/eval/team and /v1/chat/completions.
Functional Flow (This File): Provisions eval team key, launches 50 concurrent SSE streams with cache bypass (temperature=0.9), and computes p50/p95/max end-to-end latency.
Post-Flow (Downstream): Prints end-to-end stream duration percentiles across concurrent connections.
"""

from __future__ import annotations

import asyncio
import os
import statistics
import time
from typing import List

import httpx

BASE_URL = os.getenv("LOAD_TEST_URL", "http://localhost:8000")


async def _single_stream(client: httpx.AsyncClient, api_key: str, idx: int) -> float:
    t0 = time.perf_counter()
    async with client.stream(
        "POST",
        f"{BASE_URL}/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": "auto",
            "stream": True,
            "temperature": 0.9,  # bypass cache so full hot-path runs
            "messages": [{"role": "user", "content": f"Load stream #{idx} check order status"}],
        },
        timeout=30.0,
    ) as resp:
        resp.raise_for_status()
        async for _ in resp.aiter_bytes():
            pass
    return (time.perf_counter() - t0) * 1000.0


async def run_50_concurrent_streams() -> None:
    async with httpx.AsyncClient() as client:
        team_res = await client.post(f"{BASE_URL}/api/eval/team", json={"rpm": 5000, "budget_inr": 50000})
        team_res.raise_for_status()
        api_key = team_res.json()["api_key"]

        latencies: List[float] = await asyncio.gather(
            *[_single_stream(client, api_key, i) for i in range(50)]
        )
        ordered = sorted(latencies)
        p50 = statistics.median(ordered)
        p95 = ordered[int(0.95 * (len(ordered) - 1))]
        print(f"50 Concurrent SSE Streams -> p50={p50:.2f}ms, p95={p95:.2f}ms, max={ordered[-1]:.2f}ms")


if __name__ == "__main__":
    asyncio.run(run_50_concurrent_streams())

