"""
[ZONE: connecting_services | LAYER: logic] connecting_services/trace_pipeline/logic/transform.py
Role: Transform raw Redis Stream dicts into typed OpenSearch trace documents.
Pre-Flow (Upstream): Raw XREADGROUP string dicts pulled from tomato:traces in trace_pipeline/orchestration/worker.py.
Functional Flow (This File): Parses ints/floats/booleans, preserves ab_variant/is_shadow/parent_trace_id, and runs defensive PII scrub via scrubber.py.
Post-Flow (Downstream): Typed OpenSearch documents passed to stores.py bulk_index_traces.
"""

from __future__ import annotations

from typing import Any, Dict

from connecting_services.trace_pipeline.security.scrubber import ensure_trace_pii_free


def stream_entry_to_trace_doc(fields: Dict[str, str]) -> Dict[str, Any]:
    """Normalize stringified Redis Stream fields into typed OpenSearch document."""
    return {
        "trace_id": fields.get("trace_id", ""),
        "parent_trace_id": fields.get("parent_trace_id") or None,
        "team_id": fields.get("team_id", ""),
        "route_policy": fields.get("route_policy", "cheapest"),
        "provider": fields.get("provider", ""),
        "model": fields.get("model", ""),
        "prompt_version": int(fields.get("prompt_version") or 1),
        "ab_variant": fields.get("ab_variant") or None,
        "is_shadow": fields.get("is_shadow", "false").lower() == "true",
        "input_tokens": int(fields.get("input_tokens") or 0),
        "output_tokens": int(fields.get("output_tokens") or 0),
        "cost_inr": float(fields.get("cost_inr") or 0.0),
        "latency_ms": float(fields.get("latency_ms") or 0.0),
        "gateway_overhead_ms": float(fields.get("gateway_overhead_ms") or 0.0),
        "cache_hit": fields.get("cache_hit", "false").lower() == "true",
        "fallback_used": fields.get("fallback_used", "false").lower() == "true",
        "status_code": int(fields.get("status_code") or 200),
        "redacted_prompt": ensure_trace_pii_free(fields.get("redacted_prompt", "")),
        "timestamp": fields.get("timestamp", ""),
    }

