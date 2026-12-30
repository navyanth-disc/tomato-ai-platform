"""
[ZONE: backend | LAYER: integration] backend/eval_runner/integration/gateway_client.py
Role: Gateway HTTP client for executing prompt v1 vs v2 eval jobs through edge_nginx.
Pre-Flow (Upstream): Eval job loop in backend/eval_runner/orchestration/runner.py.
Functional Flow (This File): Calls POST /v1/chat/completions with temperature=0.0 and captures response text, token counts, and end-to-end latency.
Post-Flow (Downstream): Outputs and latency metrics passed to scoring.py and stored in Postgres eval_runs.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Tuple

import httpx


async def run_prompt_through_gateway(
    client: httpx.AsyncClient,
    gateway_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
) -> Tuple[str, int, int, float]:
    start = time.perf_counter()
    resp = await client.post(
        f"{gateway_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        },
        timeout=45.0,
    )
    latency_ms = (time.perf_counter() - start) * 1000.0
    resp.raise_for_status()
    data: Dict[str, Any] = resp.json()
    content = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    return (
        str(content),
        int(usage.get("prompt_tokens", 0)),
        int(usage.get("completion_tokens", 0)),
        latency_ms,
    )
