"""
[ZONE: gateway_services | LAYER: integration] gateway_services/llm_gateway/integration/providers_and_stores.py
Role: Pre-heated integrations: Gemini & Groq httpx adapters, Qdrant semantic cache, Redis & Postgres.
Pre-Flow (Upstream): Cache-key / routing decisions from routing_and_cache.py and scrubbed messages from guardrails.py via app.py.
Functional Flow (This File): Performs FastEmbed + Qdrant team-isolated L2 semantic cache lookup/upsert, and calls Gemini/Groq OpenAI-compatible endpoints (stream & non-stream).
Post-Flow (Downstream): Returns completions/SSE chunks to app.py and emits usage/latency metrics for Redis XADD tomato:traces.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, FieldCondition, Filter, MatchValue, PointStruct, VectorParams

PROVIDER_ENDPOINTS: Dict[str, str] = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
}


def get_provider_api_key(provider: str) -> str:
    if provider == "gemini":
        return os.getenv("GEMINI_API_KEY", "")
    if provider == "groq":
        return os.getenv("GROQ_API_KEY", "")
    return ""


class SemanticCacheStore:
    """Qdrant L2 vector cache partitioned strictly by team_id, policy, prompt_version & schema."""

    def __init__(self, qdrant: Optional[AsyncQdrantClient], collection: str = "semantic_cache") -> None:
        self._qdrant = qdrant
        self._collection = collection
        self._embedder = None
        self._dim = 384

    async def initialize(self) -> None:
        try:
            from fastembed import TextEmbedding

            self._embedder = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")
            _ = list(self._embedder.embed(["warmup"]))[0]
        except Exception:
            self._embedder = None

        if self._qdrant is not None:
            try:
                cols = await self._qdrant.get_collections()
                if not any(c.name == self._collection for c in cols.collections):
                    await self._qdrant.create_collection(
                        collection_name=self._collection,
                        vectors_config=VectorParams(size=self._dim, distance=Distance.COSINE),
                    )
            except Exception:
                self._qdrant = None

    def embed_text(self, text: str) -> List[float]:
        if self._embedder is not None:
            vec = list(self._embedder.embed([text]))[0]
            return [float(x) for x in vec]
        # Deterministic lightweight n-gram bag-of-hashes fallback when offline
        vec = [0.0] * self._dim
        for tok in text.lower().split():
            h = int(hashlib.md5(tok.encode("utf-8"), usedforsecurity=False).hexdigest(), 16)
            vec[h % self._dim] += 1.0
        norm = sum(v * v for v in vec) ** 0.5 or 1.0
        return [v / norm for v in vec]

    async def lookup(
        self,
        team_id: str,
        policy_key: str,
        prompt_version: int,
        prompt_text: str,
        threshold: float,
    ) -> Optional[Dict[str, Any]]:
        if self._qdrant is None:
            return None
        try:
            vec = self.embed_text(prompt_text)
            now_ts = time.time()
            res = await self._qdrant.query_points(
                collection_name=self._collection,
                query=vec,
                limit=1,
                score_threshold=threshold,
                query_filter=Filter(
                    must=[
                        FieldCondition(key="team_id", match=MatchValue(value=team_id)),
                        FieldCondition(key="policy_key", match=MatchValue(value=policy_key)),
                        FieldCondition(key="prompt_version", match=MatchValue(value=prompt_version)),
                    ]
                ),
            )
            if not res.points:
                return None
            point = res.points[0]
            payload = point.payload or {}
            if float(payload.get("expires_at", 0)) < now_ts:
                return None
            return json.loads(str(payload["response_json"]))
        except Exception:
            return None

    async def store(
        self,
        team_id: str,
        policy_key: str,
        prompt_version: int,
        prompt_text: str,
        response_obj: Dict[str, Any],
        ttl_seconds: int,
    ) -> None:
        if self._qdrant is None:
            return
        try:
            vec = self.embed_text(prompt_text)
            await self._qdrant.upsert(
                collection_name=self._collection,
                points=[
                    PointStruct(
                        id=str(uuid.uuid4()),
                        vector=vec,
                        payload={
                            "team_id": team_id,
                            "policy_key": policy_key,
                            "prompt_version": prompt_version,
                            "expires_at": time.time() + ttl_seconds,
                            "response_json": json.dumps(response_obj),
                        },
                    )
                ],
            )
        except Exception:
            pass


async def call_provider_non_stream(
    http: httpx.AsyncClient,
    provider: str,
    model: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """Execute non-streaming OpenAI-compatible request against Gemini, Groq, or test stub."""
    if os.getenv("TOMATO_UPSTREAM_STUB", "false").lower() == "true":
        return _stub_completion(provider, model, payload)

    api_key = get_provider_api_key(provider)
    if not api_key:
        raise httpx.HTTPStatusError(
            f"Missing API key for provider {provider}",
            request=httpx.Request("POST", PROVIDER_ENDPOINTS[provider]),
            response=httpx.Response(503),
        )
    req_body = {k: v for k, v in payload.items() if k != "metadata"}
    req_body["model"] = model
    req_body["stream"] = False
    resp = await http.post(
        PROVIDER_ENDPOINTS[provider],
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=req_body,
    )
    resp.raise_for_status()
    return resp.json()


async def stream_provider_sse(
    http: httpx.AsyncClient,
    provider: str,
    model: str,
    payload: Dict[str, Any],
    usage_out: Dict[str, int],
) -> AsyncIterator[bytes]:
    """
    Stream SSE chunks from Gemini/Groq/stub, injecting stream_options.include_usage=True
    and fixing Gemini's finish_reason quirk when delta.tool_calls appear.
    """
    if os.getenv("TOMATO_UPSTREAM_STUB", "false").lower() == "true":
        stub = _stub_completion(provider, model, payload)
        text = stub["choices"][0]["message"].get("content") or ""
        chunk = {
            "id": stub["id"],
            "object": "chat.completion.chunk",
            "model": model,
            "choices": [{"index": 0, "delta": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            "usage": stub["usage"],
        }
        usage_out["prompt_tokens"] = stub["usage"]["prompt_tokens"]
        usage_out["completion_tokens"] = stub["usage"]["completion_tokens"]
        yield f"data: {json.dumps(chunk)}\n\n".encode("utf-8")
        yield b"data: [DONE]\n\n"
        return

    api_key = get_provider_api_key(provider)
    if not api_key:
        raise httpx.HTTPStatusError(
            f"Missing API key for provider {provider}",
            request=httpx.Request("POST", PROVIDER_ENDPOINTS[provider]),
            response=httpx.Response(503),
        )

    req_body = {k: v for k, v in payload.items() if k != "metadata"}
    req_body["model"] = model
    req_body["stream"] = True
    req_body["stream_options"] = {"include_usage": True}

    saw_tool_calls = False
    async with http.stream(
        "POST",
        PROVIDER_ENDPOINTS[provider],
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=req_body,
    ) as resp:
        resp.raise_for_status()
        async for line in resp.aiter_lines():
            if not line or not line.startswith("data: "):
                continue
            raw_data = line[6:].strip()
            if raw_data == "[DONE]":
                yield b"data: [DONE]\n\n"
                break
            try:
                parsed = json.loads(raw_data)
            except Exception:
                yield (line + "\n\n").encode("utf-8")
                continue

            if parsed.get("usage"):
                usage_out["prompt_tokens"] = int(parsed["usage"].get("prompt_tokens", 0))
                usage_out["completion_tokens"] = int(parsed["usage"].get("completion_tokens", 0))

            choices = parsed.get("choices") or []
            if choices:
                delta = choices[0].get("delta") or {}
                if delta.get("tool_calls"):
                    saw_tool_calls = True
                # Gemini compatibility fix: normalize stop -> tool_calls when tools were emitted
                if saw_tool_calls and choices[0].get("finish_reason") == "stop":
                    choices[0]["finish_reason"] = "tool_calls"

            yield f"data: {json.dumps(parsed)}\n\n".encode("utf-8")


def _stub_completion(provider: str, model: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Fast deterministic upstream stub for G2 50-stream overhead testing & offline CI."""
    user_msg = str((payload.get("messages") or [{}])[-1].get("content", ""))
    if payload.get("tools"):
        msg_obj: Dict[str, Any] = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_stub_1",
                    "type": "function",
                    "function": {"name": payload["tools"][0]["function"]["name"], "arguments": "{}"},
                }
            ],
        }
        finish = "tool_calls"
    elif (payload.get("response_format") or {}).get("type") in ("json_schema", "json_object"):
        msg_obj = {"role": "assistant", "content": json.dumps({"status": "ok", "echo": user_msg[:40]})}
        finish = "stop"
    else:
        msg_obj = {"role": "assistant", "content": f"[{provider}/{model}] Processed: {user_msg[:120]}"}
        finish = "stop"

    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "message": msg_obj, "finish_reason": finish}],
        "usage": {"prompt_tokens": max(10, len(user_msg.split()) * 2), "completion_tokens": 18, "total_tokens": 28},
        "_provider": provider,
    }

