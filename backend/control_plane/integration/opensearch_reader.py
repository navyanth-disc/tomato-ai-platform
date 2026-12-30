"""
[ZONE: backend | LAYER: integration] backend/control_plane/integration/opensearch_reader.py
Role: OpenSearch analytics reader for M7 Observability, G3 Shadow Reports, and Bonus A/B metrics.
Pre-Flow (Upstream): Internal admin requests from backend/control_plane/orchestration/main.py.
Functional Flow (This File): Aggregates p50/p95 latency, INR spend, cache hits, fallbacks, shadow traffic, and A/B split metrics from tomato-traces.
Post-Flow (Downstream): JSON analytics returned via control_plane -> bff_zod_barrier -> frontend Admin UI.
"""

from __future__ import annotations

from typing import Any, Dict, List

from opensearchpy import AsyncOpenSearch


class TraceAnalyticsReader:
    """Queries OpenSearch tomato-traces index cleanly with safe empty fallbacks."""

    def __init__(self, client: AsyncOpenSearch, index_name: str = "tomato-traces") -> None:
        self._client = client
        self._index = index_name

    async def get_overview(self) -> Dict[str, Any]:
        try:
            res = await self._client.search(
                index=self._index,
                body={
                    "size": 0,
                    "query": {"term": {"is_shadow": False}},
                    "aggs": {
                        "latency_pct": {"percentiles": {"field": "latency_ms", "percents": [50, 95]}},
                        "gateway_pct": {"percentiles": {"field": "gateway_overhead_ms", "percents": [50, 95]}},
                        "total_spend": {"sum": {"field": "cost_inr"}},
                        "cache_hits": {"filter": {"term": {"cache_hit": True}}},
                        "errors": {"filter": {"range": {"status_code": {"gte": 400}}}},
                        "fallbacks": {"filter": {"term": {"fallback_used": True}}},
                        "by_team": {
                            "terms": {"field": "team_id", "size": 50},
                            "aggs": {
                                "spend_inr": {"sum": {"field": "cost_inr"}},
                                "p95_latency": {"percentiles": {"field": "latency_ms", "percents": [95]}},
                            },
                        },
                    },
                },
            )
        except Exception:
            return {
                "total_requests": 0,
                "p50_latency_ms": 0.0,
                "p95_latency_ms": 0.0,
                "gateway_p95_ms": 0.0,
                "error_rate_pct": 0.0,
                "cache_hit_rate_pct": 0.0,
                "fallback_count": 0,
                "total_spend_inr": 0.0,
                "spend_by_team": [],
            }

        total = int(res["hits"]["total"]["value"])
        aggs = res.get("aggregations", {})
        lat_vals = aggs.get("latency_pct", {}).get("values", {})
        gw_vals = aggs.get("gateway_pct", {}).get("values", {})
        hits = int(aggs.get("cache_hits", {}).get("doc_count", 0))
        errs = int(aggs.get("errors", {}).get("doc_count", 0))

        teams = [
            {
                "team_id": b["key"],
                "requests": int(b["doc_count"]),
                "spend_inr": round(float(b["spend_inr"]["value"] or 0.0), 4),
                "p95_latency_ms": round(float(b["p95_latency"]["values"].get("95.0") or 0.0), 2),
            }
            for b in aggs.get("by_team", {}).get("buckets", [])
        ]
        return {
            "total_requests": total,
            "p50_latency_ms": round(float(lat_vals.get("50.0") or 0.0), 2),
            "p95_latency_ms": round(float(lat_vals.get("95.0") or 0.0), 2),
            "gateway_p95_ms": round(float(gw_vals.get("95.0") or 0.0), 2),
            "error_rate_pct": round((errs / total * 100.0) if total else 0.0, 2),
            "cache_hit_rate_pct": round((hits / total * 100.0) if total else 0.0, 2),
            "fallback_count": int(aggs.get("fallbacks", {}).get("doc_count", 0)),
            "total_spend_inr": round(float(aggs.get("total_spend", {}).get("value") or 0.0), 4),
            "spend_by_team": teams,
        }

    async def list_recent_traces(self, limit: int = 50) -> List[Dict[str, Any]]:
        try:
            res = await self._client.search(
                index=self._index,
                body={"size": limit, "sort": [{"timestamp": {"order": "desc"}}]},
            )
            return [h["_source"] for h in res["hits"]["hits"]]
        except Exception:
            return []

    async def get_ab_and_shadow_report(self) -> Dict[str, Any]:
        try:
            res = await self._client.search(
                index=self._index,
                body={
                    "size": 0,
                    "aggs": {
                        "ab_variants": {
                            "terms": {"field": "ab_variant", "size": 10},
                            "aggs": {
                                "avg_latency": {"avg": {"field": "latency_ms"}},
                                "spend_inr": {"sum": {"field": "cost_inr"}},
                                "errors": {"filter": {"range": {"status_code": {"gte": 400}}}},
                            },
                        },
                        "shadow_vs_live": {
                            "terms": {"field": "is_shadow"},
                            "aggs": {
                                "avg_latency": {"avg": {"field": "latency_ms"}},
                                "spend_inr": {"sum": {"field": "cost_inr"}},
                            },
                        },
                    },
                },
            )
            aggs = res.get("aggregations", {})
            return {
                "ab_variants": [
                    {
                        "variant": b["key"],
                        "requests": int(b["doc_count"]),
                        "avg_latency_ms": round(float(b["avg_latency"]["value"] or 0.0), 2),
                        "spend_inr": round(float(b["spend_inr"]["value"] or 0.0), 4),
                        "errors": int(b["errors"]["doc_count"]),
                    }
                    for b in aggs.get("ab_variants", {}).get("buckets", [])
                ],
                "shadow_comparison": [
                    {
                        "is_shadow": bool(b["key"]),
                        "requests": int(b["doc_count"]),
                        "avg_latency_ms": round(float(b["avg_latency"]["value"] or 0.0), 2),
                        "spend_inr": round(float(b["spend_inr"]["value"] or 0.0), 4),
                    }
                    for b in aggs.get("shadow_vs_live", {}).get("buckets", [])
                ],
            }
        except Exception:
            return {"ab_variants": [], "shadow_comparison": []}
