"""
[ZONE: gateway_services | LAYER: orchestration] gateway_services/llm_gateway/orchestration/app.py
Role: FastAPI Hot-Path LLM Gateway (:8000): M1-M5, Chaos Hook, G3 Shadow, Bonus A/B, & /visualize.
Pre-Flow (Upstream): edge_nginx (:80) /v1/*, refund_agent (M8), eval_runner, and demo BFF requests.
Functional Flow (This File): Executes <50ms hot path: Auth -> RPM/Budget -> PII Scrub -> Topic Guard -> L1/L2 Cache -> Circuit-Breaker Provider Loop -> Async Shadow -> redis.xadd('tomato:traces').
Post-Flow (Downstream): Client SSE/JSON response, Redis Stream (tomato:traces -> connecting_services/trace_pipeline), and /visualize telemetry.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

import asyncpg
import httpx
import redis.asyncio as aioredis
from fastapi import FastAPI, Header, HTTPException, Request, status
from fastapi.responses import HTMLResponse, ORJSONResponse, StreamingResponse
from qdrant_client import AsyncQdrantClient

from gateway_services.llm_gateway.integration.memory_redis import InMemoryRedis
from gateway_services.llm_gateway.integration.providers_and_stores import (
    SemanticCacheStore,
    call_provider_non_stream,
    stream_provider_sse,
)
from gateway_services.llm_gateway.logic.routing_and_cache import (
    CircuitBreakerManager,
    build_cache_key_parts,
    compute_cost_inr,
    parse_chaos_provider,
    resolve_candidate_chain,
    select_ab_variant,
    should_bypass_cache,
)
from gateway_services.llm_gateway.orchestration.visualizer import VISUALIZER_HTML
from gateway_services.llm_gateway.security.guardrails import (
    PIIScrubber,
    check_blocked_topics,
    check_team_budget,
    enforce_rpm_limit,
    hash_api_key,
    validate_json_schema_output,
)

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://tomato:tomato_dev_password@postgres:5432/tomato_ai"
).replace("postgresql+asyncpg://", "postgresql://")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
QDRANT_URL = os.getenv("QDRANT_URL", "http://qdrant:6333")
TRACE_STREAM_KEY = os.getenv("TRACE_STREAM_KEY", "tomato:traces")
ENABLE_EVAL_HOOKS = os.getenv("ENABLE_EVAL_HOOKS", "true").lower() == "true"

_ctx: Dict[str, Any] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Fail-Fast initialization: pre-heat HTTP pools, Redis, Postgres, Qdrant, PII & FastEmbed."""
    limits = httpx.Limits(max_keepalive_connections=100, max_connections=200)
    timeout = httpx.Timeout(connect=3.0, read=30.0, write=10.0, pool=5.0)
    http_client = httpx.AsyncClient(limits=limits, timeout=timeout)

    if os.getenv("TOMATO_LOCAL_DEMO", "false").lower() == "true":
        redis_client: Any = InMemoryRedis()
    else:
        redis_client = aioredis.from_url(REDIS_URL, decode_responses=True)
    pg_pool: Optional[asyncpg.Pool] = None
    try:
        pg_pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=10)
    except Exception:
        pg_pool = None

    qdrant_client: Optional[AsyncQdrantClient] = None
    try:
        qdrant_client = AsyncQdrantClient(url=QDRANT_URL)
    except Exception:
        qdrant_client = None

    cache_store = SemanticCacheStore(qdrant_client)
    await cache_store.initialize()

    _ctx["http"] = http_client
    _ctx["redis"] = redis_client
    _ctx["pg"] = pg_pool
    _ctx["cache"] = cache_store
    _ctx["scrubber"] = PIIScrubber()
    _ctx["breakers"] = CircuitBreakerManager(failure_threshold=5, cooldown_seconds=30.0)
    yield
    await http_client.aclose()
    await redis_client.aclose()
    if pg_pool is not None:
        await pg_pool.close()
    if qdrant_client is not None:
        await qdrant_client.close()


app = FastAPI(
    title="Tomato AI LLM Gateway (Data Plane)",
    lifespan=lifespan,
    default_response_class=ORJSONResponse,
)


async def _load_key_and_team(raw_key: str) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
    """Resolve API key and team config from Redis hot cache (falling back to Postgres)."""
    redis: aioredis.Redis = _ctx["redis"]
    key_hash = hash_api_key(raw_key)
    key_raw = await redis.get(f"tomato:key:{key_hash}")
    key_data = json.loads(key_raw) if key_raw else None

    if not key_data and _ctx.get("pg") is not None:
        row = await _ctx["pg"].fetchrow(
            "SELECT team_id::text, rpm_limit, is_active FROM api_keys WHERE key_hash = $1 AND is_active = TRUE",
            key_hash,
        )
        if row:
            key_data = {"team_id": row["team_id"], "rpm_limit": int(row["rpm_limit"]), "is_active": True}
            await redis.set(f"tomato:key:{key_hash}", json.dumps(key_data))

    if not key_data or not key_data.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")

    team_id = str(key_data["team_id"])
    team_raw = await redis.get(f"tomato:team:{team_id}")
    team = json.loads(team_raw) if team_raw else None
    if not team and _ctx.get("pg") is not None:
        trow = await _ctx["pg"].fetchrow(
            """
            SELECT id::text, name, routing_policy, budget_inr::float, spent_inr::float,
                   token_limit, tokens_used, blocked_topics, shadow_config, ab_config,
                   cache_similarity_threshold::float, cache_ttl_seconds
            FROM teams WHERE id = $1::uuid
            """,
            team_id,
        )
        if trow:
            team = {
                "team_id": trow["id"],
                "name": trow["name"],
                "routing_policy": trow["routing_policy"],
                "budget_inr": float(trow["budget_inr"]),
                "spent_inr": float(trow["spent_inr"]),
                "token_limit": int(trow["token_limit"]),
                "tokens_used": int(trow["tokens_used"]),
                "blocked_topics": json.loads(trow["blocked_topics"]) if isinstance(trow["blocked_topics"], str) else trow["blocked_topics"],
                "shadow_config": json.loads(trow["shadow_config"]) if isinstance(trow["shadow_config"], str) else trow["shadow_config"],
                "ab_config": json.loads(trow["ab_config"]) if isinstance(trow["ab_config"], str) else trow["ab_config"],
                "cache_similarity_threshold": float(trow["cache_similarity_threshold"]),
                "cache_ttl_seconds": int(trow["cache_ttl_seconds"]),
            }
            await redis.set(f"tomato:team:{team_id}", json.dumps(team))
    if not team:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Team not found")
    return key_hash, key_data, team


async def _emit_trace(trace_fields: Dict[str, Any]) -> None:
    """Hot-path exit: push scrubbed trace receipt onto Redis Stream (< 1ms)."""
    redis: aioredis.Redis = _ctx["redis"]
    payload = {k: str(v) if v is not None else "" for k, v in trace_fields.items()}
    try:
        await redis.xadd(TRACE_STREAM_KEY, payload, maxlen=20000, approximate=True)
    except Exception:
        pass


async def _update_usage_and_metrics(
    team_id: str, in_tok: int, out_tok: int, cost_inr: float, cache_hit: bool
) -> None:
    redis: aioredis.Redis = _ctx["redis"]
    try:
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incr("tomato:metrics:cache_lookups")
            if cache_hit:
                pipe.incr("tomato:metrics:cache_hits")
            if in_tok + out_tok > 0:
                pipe.incrby(f"tomato:team:{team_id}:tokens_delta", in_tok + out_tok)
            if cost_inr > 0:
                pipe.incrbyfloat(f"tomato:team:{team_id}:spend_delta", cost_inr)
            await pipe.execute()

        # Keep cached team object fresh for immediate pre-budget checks
        team_raw = await redis.get(f"tomato:team:{team_id}")
        if team_raw and (cost_inr > 0 or (in_tok + out_tok) > 0):
            team = json.loads(team_raw)
            team["spent_inr"] = float(team.get("spent_inr", 0.0)) + cost_inr
            team["tokens_used"] = int(team.get("tokens_used", 0)) + in_tok + out_tok
            await redis.set(f"tomato:team:{team_id}", json.dumps(team))
    except Exception:
        pass


async def _run_shadow_clone(
    parent_trace_id: str,
    team: Dict[str, Any],
    candidate_model: str,
    scrubbed_messages: List[Dict[str, Any]],
    redacted_prompt_preview: str,
) -> None:
    """G3 async shadow call off the critical path; never alters user response."""
    t0 = time.perf_counter()
    provider = "groq" if "llama" in candidate_model else "gemini"
    try:
        res = await call_provider_non_stream(
            _ctx["http"], provider, candidate_model, {"messages": scrubbed_messages}
        )
        usage = res.get("usage", {})
        in_t = int(usage.get("prompt_tokens", 0))
        out_t = int(usage.get("completion_tokens", 0))
        cost = compute_cost_inr(candidate_model, in_t, out_t)
        await _emit_trace(
            {
                "trace_id": str(uuid.uuid4()),
                "parent_trace_id": parent_trace_id,
                "team_id": team["team_id"],
                "route_policy": team["routing_policy"],
                "provider": provider,
                "model": candidate_model,
                "prompt_version": 1,
                "ab_variant": "",
                "is_shadow": "true",
                "input_tokens": in_t,
                "output_tokens": out_t,
                "cost_inr": cost,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "gateway_overhead_ms": 0.0,
                "cache_hit": "false",
                "fallback_used": "false",
                "status_code": 200,
                "redacted_prompt": redacted_prompt_preview,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
        )
    except Exception:
        pass


@app.get("/healthz")
async def healthz() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/visualize", response_class=HTMLResponse)
async def visualize_backend() -> HTMLResponse:
    """Interactive live backend monitor opened in Antigravity Browser."""
    return HTMLResponse(VISUALIZER_HTML)


@app.get("/api/backend/state")
async def backend_state() -> Dict[str, Any]:
    """Live telemetry backing /visualize."""
    redis: aioredis.Redis = _ctx["redis"]
    breakers: CircuitBreakerManager = _ctx["breakers"]
    lookups = int(await redis.get("tomato:metrics:cache_lookups") or 0)
    hits = int(await redis.get("tomato:metrics:cache_hits") or 0)
    stream_len = int(await redis.xlen(TRACE_STREAM_KEY))
    raw_entries = await redis.xrevrange(TRACE_STREAM_KEY, count=12)
    traces = [fields for _, fields in raw_entries]
    return {
        "breakers": breakers.snapshot(),
        "cache_lookups": lookups,
        "cache_hits": hits,
        "cache_hit_rate_pct": round((hits / lookups * 100.0) if lookups else 0.0, 1),
        "stream_length": stream_len,
        "recent_traces": traces,
    }


@app.get("/api/eval/providers")
async def eval_providers() -> Dict[str, List[str]]:
    """Grader contract: exact provider names accepted by X-Tomato-Chaos."""
    if not ENABLE_EVAL_HOOKS:
        raise HTTPException(status_code=404, detail="Not found")
    return {"providers": ["gemini", "groq"]}


@app.post("/api/eval/team")
async def eval_create_team(payload: Dict[str, Any]) -> Dict[str, str]:
    """Grader contract: dynamically provision a team with optional rpm, budget_inr, blocked_topics."""
    if not ENABLE_EVAL_HOOKS:
        raise HTTPException(status_code=404, detail="Not found")
    rpm = int(payload.get("rpm") or 60)
    budget_inr = float(payload.get("budget_inr") or 1000.0)
    blocked_topics = list(payload.get("blocked_topics") or [])
    raw_key = f"tmt_eval_{secrets.token_urlsafe(20)}"
    key_hash = hash_api_key(raw_key)
    team_id = str(uuid.uuid4())
    team_name = f"eval-{team_id[:8]}"

    if _ctx.get("pg") is not None:
        async with _ctx["pg"].acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    """
                    INSERT INTO teams (name, routing_policy, budget_inr, blocked_topics)
                    VALUES ($1, 'cheapest', $2, $3::jsonb)
                    RETURNING id::text
                    """,
                    team_name,
                    budget_inr,
                    json.dumps(blocked_topics),
                )
                team_id = row["id"]
                await conn.execute(
                    """
                    INSERT INTO api_keys (team_id, label, key_prefix, key_hash, rpm_limit)
                    VALUES ($1::uuid, 'eval', $2, $3, $4)
                    """,
                    team_id,
                    raw_key[:14],
                    key_hash,
                    rpm,
                )

    redis: aioredis.Redis = _ctx["redis"]
    await redis.set(
        f"tomato:key:{key_hash}",
        json.dumps({"team_id": team_id, "rpm_limit": rpm, "is_active": True}),
    )
    await redis.set(
        f"tomato:team:{team_id}",
        json.dumps(
            {
                "team_id": team_id,
                "name": team_name,
                "routing_policy": "cheapest",
                "budget_inr": budget_inr,
                "spent_inr": 0.0,
                "token_limit": 1_000_000,
                "tokens_used": 0,
                "blocked_topics": blocked_topics,
                "shadow_config": {"enabled": False, "candidate_model": None, "sample_rate": 0.0},
                "ab_config": {"enabled": False, "variant_a": None, "variant_b": None, "split_b_percent": 0},
                "cache_similarity_threshold": 0.92,
                "cache_ttl_seconds": 3600,
            }
        ),
    )
    return {"api_key": raw_key}


@app.post("/v1/chat/completions")
async def chat_completions(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_tomato_chaos: Optional[str] = Header(default=None, alias="X-Tomato-Chaos"),
):
    """OpenAI-compatible hot-path completion handler (streaming, tools, chaos, cache, PII)."""
    req_start = time.perf_counter()
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Bearer token")
    raw_key = authorization.split(" ", 1)[1].strip()
    payload: Dict[str, Any] = await request.json()

    # 1. Auth + RPM + Budget Checks (M1, M3)
    key_hash, key_data, team = await _load_key_and_team(raw_key)
    await enforce_rpm_limit(_ctx["redis"], key_hash, int(key_data["rpm_limit"]))
    check_team_budget(team)

    # 2. Input Guardrails: PII Redaction + Blocked Topics (M5 + Bonus Hindi)
    scrubber: PIIScrubber = _ctx["scrubber"]
    raw_messages = payload.get("messages") or []
    scrubbed_messages, _ = scrubber.scrub_messages(raw_messages)
    blocked = check_blocked_topics(scrubbed_messages, team.get("blocked_topics") or [])
    if blocked:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"message": f"Blocked topic policy violated: {blocked}", "type": "policy_error"}},
        )

    scrubbed_payload = dict(payload)
    scrubbed_payload["messages"] = scrubbed_messages
    prompt_preview = " | ".join(str(m.get("content", "")) for m in scrubbed_messages)[:300]

    # 3. Resolve A/B variant & Policy Route (M2 + Bonus A/B)
    ab_variant, ab_model = select_ab_variant(team.get("ab_config") or {})
    requested_model = ab_model or str(payload.get("model") or "auto")
    routing_policy = str(team.get("routing_policy") or "cheapest")
    prompt_version = int((payload.get("metadata") or {}).get("prompt_version") or 1)
    is_stream = bool(payload.get("stream", False))
    trace_id = str(uuid.uuid4())

    # 4. Semantic Cache Check (M4: bypass on tools or temperature > 0.3)
    bypass = should_bypass_cache(scrubbed_payload)
    l1_key, canonical_prompt = build_cache_key_parts(
        team["team_id"],
        f"{routing_policy}:{requested_model}",
        prompt_version,
        payload.get("response_format"),
        scrubbed_messages,
    )
    redis: aioredis.Redis = _ctx["redis"]
    cache_store: SemanticCacheStore = _ctx["cache"]

    if not bypass:
        cached_raw = await redis.get(l1_key)
        cached_obj = json.loads(cached_raw) if cached_raw else None
        if cached_obj is None:
            cached_obj = await cache_store.lookup(
                team["team_id"],
                f"{routing_policy}:{requested_model}",
                prompt_version,
                canonical_prompt,
                float(team.get("cache_similarity_threshold", 0.92)),
            )
        if cached_obj is not None:
            overhead_ms = round((time.perf_counter() - req_start) * 1000.0, 2)
            await _update_usage_and_metrics(team["team_id"], 0, 0, 0.0, cache_hit=True)
            await _emit_trace(
                {
                    "trace_id": trace_id,
                    "parent_trace_id": "",
                    "team_id": team["team_id"],
                    "route_policy": routing_policy,
                    "provider": "cache",
                    "model": cached_obj.get("model", requested_model),
                    "prompt_version": prompt_version,
                    "ab_variant": ab_variant or "",
                    "is_shadow": "false",
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cost_inr": 0.0,
                    "latency_ms": overhead_ms,
                    "gateway_overhead_ms": overhead_ms,
                    "cache_hit": "true",
                    "fallback_used": "false",
                    "status_code": 200,
                    "redacted_prompt": prompt_preview,
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
            )
            if is_stream:
                content = cached_obj["choices"][0]["message"].get("content", "")
                async def _cached_sse() -> AsyncIterator[bytes]:
                    chunk = {
                        "id": cached_obj.get("id", f"chatcmpl-{trace_id[:8]}"),
                        "object": "chat.completion.chunk",
                        "model": cached_obj.get("model", requested_model),
                        "choices": [{"index": 0, "delta": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
                    }
                    yield f"data: {json.dumps(chunk)}\n\n".encode("utf-8")
                    yield b"data: [DONE]\n\n"

                return StreamingResponse(
                    _cached_sse(),
                    media_type="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
                )
            return ORJSONResponse(cached_obj)

    # 5. Policy Routing, Chaos Hook & Circuit Breaker Fallback (M2)
    chaos_provider = parse_chaos_provider(x_tomato_chaos)
    candidates = resolve_candidate_chain(requested_model, routing_policy)
    breakers: CircuitBreakerManager = _ctx["breakers"]
    pre_upstream_ms = (time.perf_counter() - req_start) * 1000.0

    # Streaming path
    if is_stream:
        chosen_pair = None
        fallback_used = False
        for idx, (prov, mod) in enumerate(candidates):
            if chaos_provider == prov or not breakers.allow_request(prov):
                fallback_used = True
                continue
            chosen_pair = (prov, mod)
            if idx > 0:
                fallback_used = True
            break

        if chosen_pair is None:
            raise HTTPException(status_code=503, detail="All upstream providers unavailable")

        prov, mod = chosen_pair
        usage_out = {"prompt_tokens": 0, "completion_tokens": 0}

        async def _sse_gen() -> AsyncIterator[bytes]:
            nonlocal prov, mod, fallback_used
            stream_err = False
            try:
                async for chunk in stream_provider_sse(_ctx["http"], prov, mod, scrubbed_payload, usage_out):
                    yield chunk
                breakers.record_success(prov)
            except Exception:
                breakers.record_failure(prov)
                # Attempt single fallback stream if primary failed before yielding
                alt = next(((p, m) for p, m in candidates if p != prov and p != chaos_provider and breakers.allow_request(p)), None)
                if alt:
                    fallback_used = True
                    prov, mod = alt
                    try:
                        async for chunk in stream_provider_sse(_ctx["http"], prov, mod, scrubbed_payload, usage_out):
                            yield chunk
                        breakers.record_success(prov)
                    except Exception:
                        breakers.record_failure(prov)
                        stream_err = True
                else:
                    stream_err = True
            finally:
                total_ms = round((time.perf_counter() - req_start) * 1000.0, 2)
                in_t = usage_out["prompt_tokens"]
                out_t = usage_out["completion_tokens"]
                cost = compute_cost_inr(mod, in_t, out_t)
                await _update_usage_and_metrics(team["team_id"], in_t, out_t, cost, cache_hit=False)
                await _emit_trace(
                    {
                        "trace_id": trace_id,
                        "parent_trace_id": "",
                        "team_id": team["team_id"],
                        "route_policy": routing_policy,
                        "provider": prov,
                        "model": mod,
                        "prompt_version": prompt_version,
                        "ab_variant": ab_variant or "",
                        "is_shadow": "false",
                        "input_tokens": in_t,
                        "output_tokens": out_t,
                        "cost_inr": cost,
                        "latency_ms": total_ms,
                        "gateway_overhead_ms": round(pre_upstream_ms + 1.0, 2),
                        "cache_hit": "false",
                        "fallback_used": "true" if fallback_used else "false",
                        "status_code": 502 if stream_err else 200,
                        "redacted_prompt": prompt_preview,
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    }
                )

        return StreamingResponse(
            _sse_gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
        )

    # Non-streaming path with retries/backoff + JSON-schema 1-attempt repair (M2, M5)
    result_obj: Optional[Dict[str, Any]] = None
    used_prov, used_mod = candidates[0]
    fallback_used = False
    upstream_total_ms = 0.0

    for idx, (prov, mod) in enumerate(candidates):
        if chaos_provider == prov:
            fallback_used = True
            continue
        if not breakers.allow_request(prov):
            fallback_used = True
            continue
        for attempt in range(2):
            t_up = time.perf_counter()
            try:
                result_obj = await call_provider_non_stream(_ctx["http"], prov, mod, scrubbed_payload)
                upstream_total_ms += (time.perf_counter() - t_up) * 1000.0
                breakers.record_success(prov)
                used_prov, used_mod = prov, mod
                if idx > 0:
                    fallback_used = True
                break
            except Exception:
                upstream_total_ms += (time.perf_counter() - t_up) * 1000.0
                breakers.record_failure(prov)
                await asyncio.sleep(0.05 * (2**attempt))
        if result_obj is not None:
            break
        fallback_used = True

    if result_obj is None:
        raise HTTPException(status_code=502, detail="All upstream LLM providers failed")

    # 6. JSON Schema Output Validation + max 1 automatic repair retry (M5)
    resp_fmt = payload.get("response_format")
    msg_content = (result_obj.get("choices") or [{}])[0].get("message", {}).get("content")
    if isinstance(msg_content, str):
        schema_err = validate_json_schema_output(msg_content, resp_fmt)
        if schema_err:
            repair_payload = dict(scrubbed_payload)
            repair_payload["messages"] = scrubbed_messages + [
                {"role": "assistant", "content": msg_content},
                {
                    "role": "user",
                    "content": f"Your previous output failed JSON validation ({schema_err}). Return ONLY valid JSON matching the schema.",
                },
            ]
            try:
                repaired = await call_provider_non_stream(_ctx["http"], used_prov, used_mod, repair_payload)
                result_obj = repaired
            except Exception:
                pass

    # 7. Accounting, Cache Save, G3 Shadow Dispatch & Hot-Path Exit (XADD)
    usage = result_obj.get("usage") or {}
    in_t = int(usage.get("prompt_tokens", 0))
    out_t = int(usage.get("completion_tokens", 0))
    cost = compute_cost_inr(used_mod, in_t, out_t)
    await _update_usage_and_metrics(team["team_id"], in_t, out_t, cost, cache_hit=False)

    if not bypass:
        ttl = int(team.get("cache_ttl_seconds", 3600))
        await redis.setex(l1_key, ttl, json.dumps(result_obj))
        await cache_store.store(
            team["team_id"], f"{routing_policy}:{requested_model}", prompt_version, canonical_prompt, result_obj, ttl
        )

    shadow_cfg = team.get("shadow_config") or {}
    if shadow_cfg.get("enabled") and shadow_cfg.get("candidate_model"):
        import random
        if random.random() <= float(shadow_cfg.get("sample_rate", 0.0)):  # noqa: S311
            asyncio.create_task(
                _run_shadow_clone(
                    trace_id, team, str(shadow_cfg["candidate_model"]), scrubbed_messages, prompt_preview
                )
            )

    total_ms = round((time.perf_counter() - req_start) * 1000.0, 2)
    overhead_ms = max(0.5, round(total_ms - upstream_total_ms, 2))
    await _emit_trace(
        {
            "trace_id": trace_id,
            "parent_trace_id": "",
            "team_id": team["team_id"],
            "route_policy": routing_policy,
            "provider": used_prov,
            "model": used_mod,
            "prompt_version": prompt_version,
            "ab_variant": ab_variant or "",
            "is_shadow": "false",
            "input_tokens": in_t,
            "output_tokens": out_t,
            "cost_inr": cost,
            "latency_ms": total_ms,
            "gateway_overhead_ms": overhead_ms,
            "cache_hit": "false",
            "fallback_used": "true" if fallback_used else "false",
            "status_code": 200,
            "redacted_prompt": prompt_preview,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    )
    return ORJSONResponse(result_obj)
