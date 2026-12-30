"""
[ZONE: connecting_services | LAYER: orchestration] connecting_services/mcp_analytics/orchestration/server.py
Role: FastMCP Bonus Server exposing Tools, Resources, and Prompts over stdio or HTTP (:8002).
Pre-Flow (Upstream): edge_nginx (:80) /mcp route or stdio MCP clients (verified by mcp_analytics/security/guard.py).
Functional Flow (This File): Exposes get_top_spending_teams, get_team_metrics, get_provider_health, get_ab_and_shadow_report, get_eval_comparison via AnalyticsReaders.
Post-Flow (Downstream): Queries OpenSearch, Postgres, and Redis via readers.py and returns MCP responses.
"""

from __future__ import annotations

import os
import sys
from typing import Any, Dict, List

import asyncpg
import redis.asyncio as aioredis
from mcp.server.fastmcp import FastMCP
from opensearchpy import AsyncOpenSearch

from connecting_services.mcp_analytics.integration.readers import AnalyticsReaders

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://tomato:tomato_dev_password@postgres:5432/tomato_ai"
).replace("postgresql+asyncpg://", "postgresql://")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200")

mcp = FastMCP("tomato-analytics", host=os.getenv("MCP_HOST", "127.0.0.1"), port=8002)

_readers: AnalyticsReaders | None = None


async def _get_readers() -> AnalyticsReaders:
    global _readers
    if _readers is None:
        pg = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=5)
        os_client = AsyncOpenSearch(hosts=[OPENSEARCH_URL], verify_certs=False)
        redis = aioredis.from_url(REDIS_URL, decode_responses=True)
        _readers = AnalyticsReaders(pg, os_client, redis)
    return _readers


@mcp.tool()
async def get_top_spending_teams(days: int = 1, limit: int = 10) -> List[Dict[str, Any]]:
    """Return top spending Tomato product teams in INR (answers: 'which team spent the most yesterday?')."""
    readers = await _get_readers()
    return await readers.top_spending_teams(days=days, limit=limit)


@mcp.tool()
async def get_team_metrics(team_name: str) -> Dict[str, Any]:
    """Return p50/p95 latency, cache hit rate, error rate, and INR spend for a given team."""
    readers = await _get_readers()
    return await readers.team_metrics(team_name)


@mcp.tool()
async def get_provider_health() -> Dict[str, Any]:
    """Return active providers and global cache hit-rate telemetry."""
    readers = await _get_readers()
    return await readers.provider_health()


@mcp.tool()
async def get_ab_and_shadow_report(team_name: str) -> Dict[str, Any]:
    """Summarize G3 shadow traffic and Bonus A/B variant configuration for a team."""
    readers = await _get_readers()
    return await readers.team_metrics(team_name)


@mcp.tool()
async def get_eval_comparison(prompt_name: str = "refund_resolution") -> List[Dict[str, Any]]:
    """Return recent RAGAS prompt v1 vs v2 comparison runs for a prompt."""
    readers = await _get_readers()
    return await readers.eval_comparison(prompt_name)


@mcp.resource("tomato://teams/budgets")
async def resource_team_budgets() -> str:
    """Read-only JSON snapshot of all team budgets and spend."""
    readers = await _get_readers()
    return await readers.active_budgets_resource()


@mcp.resource("tomato://prompts/active")
async def resource_active_prompts() -> str:
    """Read-only JSON snapshot of currently promoted prompts."""
    readers = await _get_readers()
    return await readers.active_prompts_resource()


@mcp.prompt()
def daily_spend_audit(days: int = 1) -> str:
    """Prompt template for auditing yesterday's team spend and anomalies."""
    return (
        f"Call get_top_spending_teams(days={days}) and get_provider_health(), "
        "identify the highest-spending team in INR, and flag any team above 80% budget utilization."
    )


if __name__ == "__main__":
    if "--stdio" in sys.argv:
        mcp.run(transport="stdio")
    else:
        mcp.run(transport="streamable-http")

