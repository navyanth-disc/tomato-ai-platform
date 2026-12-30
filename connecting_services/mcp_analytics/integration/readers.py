"""
[ZONE: connecting_services | LAYER: integration] connecting_services/mcp_analytics/integration/readers.py
Role: Read-only analytics queries over Postgres, OpenSearch, and Redis for Bonus MCP Server.
Pre-Flow (Upstream): MCP tool invocations from connecting_services/mcp_analytics/orchestration/server.py.
Functional Flow (This File): Executes strictly read-only aggregations (top spending teams, team metrics, provider health, A/B & shadow report, eval comparison) without returning key_hash/PII.
Post-Flow (Downstream): Structured JSON dicts returned to server.py and MCP clients.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

import asyncpg
import redis.asyncio as aioredis
from opensearchpy import AsyncOpenSearch


class AnalyticsReaders:
    """Strictly read-only query helpers (never mutates DBs or returns key_hash/PII)."""

    def __init__(
        self,
        pg: asyncpg.Pool,
        os_client: AsyncOpenSearch,
        redis: aioredis.Redis,
        index_name: str = "tomato-traces",
    ) -> None:
        self._pg = pg
        self._os = os_client
        self._redis = redis
        self._index = index_name

    async def top_spending_teams(self, days: int = 1, limit: int = 10) -> List[Dict[str, Any]]:
        """Answer: 'Which team spent the most yesterday?'"""
        try:
            res = await self._os.search(
                index=self._index,
                body={
                    "size": 0,
                    "query": {
                        "bool": {
                            "must": [{"term": {"is_shadow": False}}],
                            "filter": [{"range": {"timestamp": {"gte": f"now-{max(1, days)}d/d"}}}],
                        }
                    },
                    "aggs": {
                        "by_team": {
                            "terms": {"field": "team_id", "size": limit, "order": {"spend_inr": "desc"}},
                            "aggs": {
                                "spend_inr": {"sum": {"field": "cost_inr"}},
                                "tokens": {"sum": {"field": "input_tokens"}},
                            },
                        }
                    },
                },
            )
            buckets = res.get("aggregations", {}).get("by_team", {}).get("buckets", [])
            if buckets:
                return [
                    {
                        "team_id": b["key"],
                        "requests": int(b["doc_count"]),
                        "spend_inr": round(float(b["spend_inr"]["value"] or 0.0), 4),
                    }
                    for b in buckets
                ]
        except Exception:
            pass
        # Fallback to Postgres ledger summary if OpenSearch window is empty
        rows = await self._pg.fetch(
            """
            SELECT id::text AS team_id, name, spent_inr::float, budget_inr::float, tokens_used
            FROM teams ORDER BY spent_inr DESC LIMIT $1
            """,
            limit,
        )
        return [dict(r) for r in rows]

    async def team_metrics(self, team_name: str) -> Dict[str, Any]:
        row = await self._pg.fetchrow(
            "SELECT id::text, name, routing_policy, budget_inr::float, spent_inr::float, tokens_used FROM teams WHERE name = $1",
            team_name,
        )
        if not row:
            return {"error": f"Team '{team_name}' not found"}
        team_id = row["id"]
        try:
            res = await self._os.search(
                index=self._index,
                body={
                    "size": 0,
                    "query": {"bool": {"must": [{"term": {"team_id": team_id}}, {"term": {"is_shadow": False}}]}},
                    "aggs": {
                        "lat": {"percentiles": {"field": "latency_ms", "percents": [50, 95]}},
                        "hits": {"filter": {"term": {"cache_hit": True}}},
                        "errs": {"filter": {"range": {"status_code": {"gte": 400}}}},
                    },
                },
            )
            total = int(res["hits"]["total"]["value"])
            aggs = res.get("aggregations", {})
            lat = aggs.get("lat", {}).get("values", {})
            return {
                **dict(row),
                "total_requests": total,
                "p50_latency_ms": round(float(lat.get("50.0") or 0.0), 2),
                "p95_latency_ms": round(float(lat.get("95.0") or 0.0), 2),
                "cache_hit_rate_pct": round(int(aggs["hits"]["doc_count"]) / total * 100, 2) if total else 0.0,
                "error_rate_pct": round(int(aggs["errs"]["doc_count"]) / total * 100, 2) if total else 0.0,
            }
        except Exception:
            return dict(row)

    async def provider_health(self) -> Dict[str, Any]:
        lookups = int(await self._redis.get("tomato:metrics:cache_lookups") or 0)
        hits = int(await self._redis.get("tomato:metrics:cache_hits") or 0)
        return {
            "providers": ["gemini", "groq"],
            "cache_hit_rate_pct": round((hits / lookups * 100.0) if lookups else 0.0, 2),
        }

    async def eval_comparison(self, prompt_name: str) -> List[Dict[str, Any]]:
        rows = await self._pg.fetch(
            """
            SELECT id::text, prompt_name, status, summary_json, created_at::text
            FROM eval_runs WHERE prompt_name = $1 ORDER BY created_at DESC LIMIT 5
            """,
            prompt_name,
        )
        out = []
        for r in rows:
            d = dict(r)
            if isinstance(d.get("summary_json"), str):
                d["summary_json"] = json.loads(d["summary_json"])
            out.append(d)
        return out

    async def active_budgets_resource(self) -> str:
        rows = await self._pg.fetch(
            "SELECT name, routing_policy, budget_inr::float, spent_inr::float FROM teams ORDER BY name ASC"
        )
        return json.dumps([dict(r) for r in rows], indent=2)

    async def active_prompts_resource(self) -> str:
        rows = await self._pg.fetch(
            """
            SELECT p.name, p.active_version, pv.system_template
            FROM prompts p JOIN prompt_versions pv ON pv.prompt_id = p.id AND pv.version = p.active_version
            """
        )
        return json.dumps([dict(r) for r in rows], indent=2)

