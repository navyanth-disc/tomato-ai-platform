"""
[ZONE: connecting_services | LAYER: orchestration] connecting_services/trace_pipeline/orchestration/worker.py
Role: Async Redis Streams consumer worker (XREADGROUP -> OpenSearch/Postgres -> XACK).
Pre-Flow (Upstream): Redis Stream tomato:traces populated asynchronously by llm_gateway/orchestration/app.py (redis.xadd).
Functional Flow (This File): Pulls batches via XREADGROUP (trace-workers), normalizes via transform.py, writes to OpenSearch/Postgres via stores.py, and sends XACK.
Post-Flow (Downstream): OpenSearch tomato-traces index, Postgres usage ledger, and acknowledged Redis Stream entries.
"""

from __future__ import annotations

import asyncio
import os
import socket
from typing import Any, Dict, List

import asyncpg
import redis.asyncio as aioredis
from opensearchpy import AsyncOpenSearch

from connecting_services.trace_pipeline.integration.stores import (
    bulk_index_traces,
    ensure_trace_index,
    sync_usage_to_postgres,
)
from connecting_services.trace_pipeline.logic.transform import stream_entry_to_trace_doc

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200")
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://tomato:tomato_dev_password@postgres:5432/tomato_ai"
).replace("postgresql+asyncpg://", "postgresql://")
STREAM_KEY = os.getenv("TRACE_STREAM_KEY", "tomato:traces")
GROUP_NAME = os.getenv("TRACE_CONSUMER_GROUP", "trace-workers")
INDEX_NAME = os.getenv("TRACE_INDEX_NAME", "tomato-traces")


async def run_worker() -> None:
    redis = aioredis.from_url(REDIS_URL, decode_responses=True)
    os_client = AsyncOpenSearch(hosts=[OPENSEARCH_URL], verify_certs=False)
    pg_pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=5)

    await ensure_trace_index(os_client, INDEX_NAME)
    try:
        await redis.xgroup_create(STREAM_KEY, GROUP_NAME, id="0", mkstream=True)
    except Exception:
        pass  # Group already exists

    consumer_name = f"worker-{socket.gethostname()}"
    try:
        while True:
            resp = await redis.xreadgroup(
                groupname=GROUP_NAME,
                consumername=consumer_name,
                streams={STREAM_KEY: ">"},
                count=50,
                block=2000,
            )
            if not resp:
                continue
            msg_ids: List[str] = []
            docs: List[Dict[str, Any]] = []
            for _, entries in resp:
                for msg_id, fields in entries:
                    msg_ids.append(msg_id)
                    docs.append(stream_entry_to_trace_doc(fields))

            await bulk_index_traces(os_client, INDEX_NAME, docs)
            await sync_usage_to_postgres(pg_pool, docs)
            # XACK ONLY after both OpenSearch & Postgres safely persist the batch
            if msg_ids:
                await redis.xack(STREAM_KEY, GROUP_NAME, *msg_ids)
    finally:
        await os_client.close()
        await redis.aclose()
        await pg_pool.close()


if __name__ == "__main__":
    asyncio.run(run_worker())

