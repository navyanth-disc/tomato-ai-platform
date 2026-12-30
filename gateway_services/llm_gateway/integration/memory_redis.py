"""
[ZONE: gateway_services | LAYER: integration] gateway_services/llm_gateway/integration/memory_redis.py
Role: In-memory async Redis shim for standalone local demo/testing without a live Redis daemon.
Pre-Flow (Upstream): llm_gateway/orchestration/app.py (when REDIS_URL is unavailable or TOMATO_LOCAL_DEMO=true).
Functional Flow (This File): Implements async zset, hash, counter, pipeline, and XADD/XREVRANGE stream methods in memory.
Post-Flow (Downstream): Consumed by guardrails.py (RPM/budget), app.py (L1 cache & tomato:traces stream), and visualizer.py.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple


class _MemoryPipeline:
    def __init__(self, store: "InMemoryRedis") -> None:
        self._store = store
        self._ops: List[Tuple[str, Tuple[Any, ...]]] = []

    async def __aenter__(self) -> "_MemoryPipeline":
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    def zremrangebyscore(self, *args: Any) -> None:
        self._ops.append(("zrem", args))

    def zadd(self, *args: Any) -> None:
        self._ops.append(("zadd", args))

    def zcard(self, *args: Any) -> None:
        self._ops.append(("zcard", args))

    def expire(self, *args: Any) -> None:
        self._ops.append(("expire", args))

    def incr(self, *args: Any) -> None:
        self._ops.append(("incr", args))

    def incrby(self, *args: Any) -> None:
        self._ops.append(("incrby", args))

    def incrbyfloat(self, *args: Any) -> None:
        self._ops.append(("incrbyfloat", args))

    async def execute(self) -> List[Any]:
        results: List[Any] = []
        for op, args in self._ops:
            if op == "zrem":
                k, min_s, max_s = args
                z = self._store.zsets.setdefault(k, {})
                self._store.zsets[k] = {m: s for m, s in z.items() if not (min_s <= s <= max_s)}
                results.append(0)
            elif op == "zadd":
                k, mapping = args
                z = self._store.zsets.setdefault(k, {})
                z.update(mapping)
                results.append(len(mapping))
            elif op == "zcard":
                k = args[0]
                results.append(len(self._store.zsets.get(k, {})))
            elif op == "expire":
                results.append(True)
            elif op == "incr":
                k = args[0]
                val = int(self._store.kv.get(k, 0)) + 1
                self._store.kv[k] = str(val)
                results.append(val)
            elif op == "incrby":
                k, amt = args
                val = int(self._store.kv.get(k, 0)) + int(amt)
                self._store.kv[k] = str(val)
                results.append(val)
            elif op == "incrbyfloat":
                k, amt = args
                val = float(self._store.kv.get(k, 0.0)) + float(amt)
                self._store.kv[k] = str(val)
                results.append(val)
        return results


class InMemoryRedis:
    """Drop-in subset of redis.asyncio.Redis for local demo and unit tests."""

    def __init__(self) -> None:
        self.kv: Dict[str, str] = {}
        self.zsets: Dict[str, Dict[str, float]] = {}
        self.streams: List[Tuple[str, Dict[str, str]]] = []

    def pipeline(self, transaction: bool = True) -> _MemoryPipeline:
        return _MemoryPipeline(self)

    async def get(self, key: str) -> Optional[str]:
        return self.kv.get(key)

    async def set(self, key: str, value: str) -> None:
        self.kv[key] = value

    async def setex(self, key: str, ttl: int, value: str) -> None:
        self.kv[key] = value

    async def delete(self, key: str) -> None:
        self.kv.pop(key, None)

    async def xadd(self, stream: str, fields: Dict[str, str], **kwargs: Any) -> str:
        eid = f"{int(time.time()*1000)}-{len(self.streams)}"
        self.streams.append((eid, fields))
        if len(self.streams) > 500:
            self.streams = self.streams[-500:]
        return eid

    async def xlen(self, stream: str) -> int:
        return len(self.streams)

    async def xrevrange(self, stream: str, count: int = 10) -> List[Tuple[str, Dict[str, str]]]:
        return list(reversed(self.streams[-count:]))

    async def aclose(self) -> None:
        return None

