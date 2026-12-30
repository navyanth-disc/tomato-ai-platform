"""
[ZONE: connecting_services | LAYER: integration] connecting_services/trace_pipeline/integration/stores.py
Role: OpenSearch bulk index writer & Postgres usage ledger sync for trace_pipeline.
Pre-Flow (Upstream): Normalized trace documents from connecting_services/trace_pipeline/orchestration/worker.py.
Functional Flow (This File): Ensures tomato-traces OpenSearch index mapping exists, bulk-indexes trace batches, and syncs team token/INR spend to Postgres off the hot path.
Post-Flow (Downstream): OpenSearch tomato-traces index (queried by control_plane & mcp_analytics) and Postgres teams table.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import asyncpg
from opensearchpy import AsyncOpenSearch


async def ensure_trace_index(os_client: AsyncOpenSearch, index_name: str) -> None:
    """Create tomato-traces index with explicit mapping if missing."""
    exists = await os_client.indices.exists(index=index_name)
    if exists:
        return
    mapping_path = Path("backend/datastores/opensearch/traces_mapping.json")
    body: Dict[str, Any] = (
        json.loads(mapping_path.read_text(encoding="utf-8"))
        if mapping_path.exists()
        else {"mappings": {"properties": {"trace_id": {"type": "keyword"}}}}
    )
    await os_client.indices.create(index=index_name, body=body, ignore=400)


async def bulk_index_traces(
    os_client: AsyncOpenSearch, index_name: str, docs: List[Dict[str, Any]]
) -> None:
    """Write a batch of traces to OpenSearch off the hot path."""
    if not docs:
        return
    lines: List[str] = []
    for d in docs:
        lines.append(json.dumps({"index": {"_index": index_name, "_id": d["trace_id"]}}))
        lines.append(json.dumps(d))
    body = "\n".join(lines) + "\n"
    await os_client.bulk(body=body, refresh=False)


async def sync_usage_to_postgres(pg: asyncpg.Pool, docs: List[Dict[str, Any]]) -> None:
    """Batch-aggregate live (non-shadow) token & INR spend into Postgres teams table."""
    agg: Dict[str, List[float]] = {}
    for d in docs:
        if d.get("is_shadow"):
            continue
        tid = d.get("team_id")
        if not tid:
            continue
        entry = agg.setdefault(tid, [0.0, 0.0])
        entry[0] += float(d.get("cost_inr", 0.0))
        entry[1] += float(int(d.get("input_tokens", 0)) + int(d.get("output_tokens", 0)))

    if not agg:
        return
    async with pg.acquire() as conn:
        for team_id, (cost, toks) in agg.items():
            if cost <= 0 and toks <= 0:
                continue
            try:
                await conn.execute(
                    """
                    UPDATE teams
                    SET spent_inr = spent_inr + $2, tokens_used = tokens_used + $3
                    WHERE id = $1::uuid
                    """,
                    team_id,
                    cost,
                    int(toks),
                )
            except Exception:
                pass

