"""
[ZONE: backend | LAYER: orchestration] backend/eval_runner/orchestration/runner.py
Role: Background Eval Runner comparing Prompt v1 vs v2 across >=2 models with RAGAS.
Pre-Flow (Upstream): Redis eval queue jobs enqueued by control_plane and Postgres eval_datasets/eval_runs rows.
Functional Flow (This File): Renders prompts safely (guard.py), runs matrix through gateway_client.py, scores via scoring.py, and updates eval_runs status/results.
Post-Flow (Downstream): Postgres eval_runs table -> displayed in frontend Prompts & RAGAS tab.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Dict, List

import asyncpg
import httpx
import redis.asyncio as aioredis

from backend.eval_runner.integration.gateway_client import run_prompt_through_gateway
from backend.eval_runner.logic.scoring import compute_cost_inr, percentile, score_with_ragas_or_fallback
from backend.eval_runner.security.guard import clamp_eval_items, render_prompt

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://tomato:tomato_dev_password@postgres:5432/tomato_ai"
).replace("postgresql+asyncpg://", "postgresql://")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
GATEWAY_URL = os.getenv("GATEWAY_BASE_URL", "http://edge-nginx/v1")


async def process_eval_run(
    pg: asyncpg.Pool, http: httpx.AsyncClient, run_id: str, eval_api_key: str
) -> None:
    run_row = await pg.fetchrow(
        """
        SELECT r.id::text, r.prompt_name, r.versions_json, r.models_json, d.items_json
        FROM eval_runs r JOIN eval_datasets d ON d.id = r.dataset_id
        WHERE r.id = $1::uuid
        """,
        run_id,
    )
    if not run_row:
        return

    await pg.execute("UPDATE eval_runs SET status = 'running' WHERE id = $1::uuid", run_id)
    versions: List[int] = (
        json.loads(run_row["versions_json"]) if isinstance(run_row["versions_json"], str) else run_row["versions_json"]
    )
    models: List[str] = (
        json.loads(run_row["models_json"]) if isinstance(run_row["models_json"], str) else run_row["models_json"]
    )
    raw_items: List[Dict[str, Any]] = (
        json.loads(run_row["items_json"]) if isinstance(run_row["items_json"], str) else run_row["items_json"]
    )
    items = clamp_eval_items(raw_items)

    prompt_rows = await pg.fetch(
        """
        SELECT pv.version, pv.system_template, pv.user_template
        FROM prompt_versions pv JOIN prompts p ON p.id = pv.prompt_id
        WHERE p.name = $1 AND pv.version = ANY($2::int[])
        """,
        run_row["prompt_name"],
        versions,
    )
    prompt_map = {int(r["version"]): dict(r) for r in prompt_rows}

    matrix: List[Dict[str, Any]] = []
    for ver in versions:
        tmpl = prompt_map.get(ver)
        if not tmpl:
            continue
        for model in models:
            latencies: List[float] = []
            total_inr = 0.0
            samples: List[Dict[str, str]] = []
            errors = 0

            for item in items:
                sys_txt = render_prompt(tmpl["system_template"], item)
                usr_txt = render_prompt(tmpl["user_template"], item)
                try:
                    ans, in_tok, out_tok, lat_ms = await run_prompt_through_gateway(
                        http, GATEWAY_URL, eval_api_key, model, sys_txt, usr_txt
                    )
                    latencies.append(lat_ms)
                    total_inr += compute_cost_inr(model, in_tok, out_tok)
                    samples.append(
                        {"question": usr_txt, "answer": ans, "ground_truth": str(item.get("expected", ""))}
                    )
                except Exception:
                    errors += 1

            score = await score_with_ragas_or_fallback(samples) if samples else {"accuracy": 0.0}
            matrix.append(
                {
                    "version": ver,
                    "model": model,
                    "samples": len(items),
                    "errors": errors,
                    "p50_latency_ms": percentile(latencies, 50),
                    "p95_latency_ms": percentile(latencies, 95),
                    "total_cost_inr": round(total_inr, 6),
                    **score,
                }
            )

    summary = {"comparisons": matrix}
    await pg.execute(
        "UPDATE eval_runs SET status = 'completed', summary_json = $2::jsonb, completed_at = NOW() WHERE id = $1::uuid",
        run_id,
        json.dumps(summary),
    )


async def worker_loop() -> None:
    pg = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=5)
    redis = aioredis.from_url(REDIS_URL, decode_responses=True)
    async with httpx.AsyncClient() as http:
        eval_key = os.getenv("EVAL_RUNNER_API_KEY", "")
        while True:
            item = await redis.brpop("tomato:eval_queue", timeout=3)
            if not item:
                continue
            _, run_id = item
            if not eval_key:
                try:
                    resp = await http.post(
                        GATEWAY_URL.replace("/v1", "/api/eval/team"),
                        json={"rpm": 120, "budget_inr": 5000.0},
                        timeout=5.0,
                    )
                    if resp.status_code < 300:
                        eval_key = resp.json()["api_key"]
                except Exception:
                    pass
            try:
                if eval_key:
                    await process_eval_run(pg, http, run_id, eval_key)
                else:
                    await pg.execute("UPDATE eval_runs SET status = 'failed' WHERE id = $1::uuid", run_id)
            except Exception:
                await pg.execute("UPDATE eval_runs SET status = 'failed' WHERE id = $1::uuid", run_id)


if __name__ == "__main__":
    asyncio.run(worker_loop())

