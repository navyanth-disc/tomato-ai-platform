"""
[ZONE: gateway_services | LAYER: logic] gateway_services/llm_gateway/logic/routing_and_cache.py
Role: Pure gateway routing policies, A/B splitting, 3-state Circuit Breaker, and Cache Key rules.
Pre-Flow (Upstream): Authenticated & PII-scrubbed chat requests from llm_gateway/orchestration/app.py.
Functional Flow (This File): Resolves static POLICY_CHAINS, evaluates A/B split & X-Tomato-Chaos header, builds team-isolated cache keys, and manages CLOSED/OPEN/HALF-OPEN breakers.
Post-Flow (Downstream): Selected (provider, model) chain & cache key passed to providers_and_stores.py and app.py.
"""

from __future__ import annotations

import hashlib
import json
import random
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

PRICING_INR_PER_1M: Dict[str, Dict[str, float]] = {
    "gemini-2.5-flash": {"input": 12.5, "output": 50.0},
    "gemini-2.5-pro": {"input": 105.0, "output": 420.0},
    "llama-3.1-8b-instant": {"input": 4.2, "output": 6.7},
    "llama-3.3-70b-versatile": {"input": 49.5, "output": 66.5},
}

POLICY_CHAINS: Dict[str, List[Tuple[str, str]]] = {
    "cheapest": [("groq", "llama-3.1-8b-instant"), ("gemini", "gemini-2.5-flash")],
    "fastest": [("groq", "llama-3.1-8b-instant"), ("gemini", "gemini-2.5-flash")],
    "best_quality": [("gemini", "gemini-2.5-pro"), ("groq", "llama-3.3-70b-versatile")],
}

KNOWN_MODEL_TO_PROVIDER: Dict[str, str] = {
    "gemini-2.5-flash": "gemini",
    "gemini-2.5-pro": "gemini",
    "llama-3.1-8b-instant": "groq",
    "llama-3.3-70b-versatile": "groq",
}


def compute_cost_inr(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    rates = PRICING_INR_PER_1M.get(model, {"input": 15.0, "output": 60.0})
    return round(
        (prompt_tokens / 1_000_000.0) * rates["input"]
        + (completion_tokens / 1_000_000.0) * rates["output"],
        6,
    )


def resolve_candidate_chain(
    requested_model: str, routing_policy: str
) -> List[Tuple[str, str]]:
    """
    Resolve ordered (provider, model) fallback chain.
    Unknown model names and 'model: auto' route by the team's routing_policy.
    """
    policy_chain = list(POLICY_CHAINS.get(routing_policy, POLICY_CHAINS["cheapest"]))
    if requested_model in KNOWN_MODEL_TO_PROVIDER:
        primary_prov = KNOWN_MODEL_TO_PROVIDER[requested_model]
        rest = [pair for pair in policy_chain if pair[0] != primary_prov]
        return [(primary_prov, requested_model)] + rest
    return policy_chain


def select_ab_variant(ab_config: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """Pick Bonus A/B variant ('A' or 'B') and optional model override."""
    if not ab_config or not ab_config.get("enabled"):
        return None, None
    split_b = int(ab_config.get("split_b_percent", 0))
    if random.randint(1, 100) <= split_b:  # noqa: S311
        return "B", ab_config.get("variant_b")
    return "A", ab_config.get("variant_a")


def parse_chaos_provider(chaos_header: Optional[str]) -> Optional[str]:
    """Parse 'X-Tomato-Chaos: fail-provider=<name>'."""
    if not chaos_header:
        return None
    for part in chaos_header.split(";"):
        part = part.strip()
        if part.startswith("fail-provider="):
            return part.split("=", 1)[1].strip().lower()
    return None


def should_bypass_cache(payload: Dict[str, Any]) -> bool:
    """Prevent wrong cached answers: bypass whenever tools are used or temperature > 0.3."""
    if payload.get("tools"):
        return True
    temp = payload.get("temperature")
    if temp is not None and float(temp) > 0.3:
        return True
    return False


def build_cache_key_parts(
    team_id: str,
    policy_or_model: str,
    prompt_version: int,
    response_format: Optional[Dict[str, Any]],
    scrubbed_messages: List[Dict[str, Any]],
) -> Tuple[str, str]:
    """Return (l1_redis_key, canonical_prompt_text) isolated per team & context invariants."""
    schema_hash = hashlib.sha256(
        json.dumps(response_format or {}, sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    prompt_text = "\n".join(
        f"{m.get('role', 'user')}: {m.get('content', '')}" for m in scrubbed_messages
    )
    digest = hashlib.sha256(
        f"{team_id}|{policy_or_model}|{prompt_version}|{schema_hash}|{prompt_text}".encode("utf-8")
    ).hexdigest()
    return f"tomato:l1:{team_id}:{digest}", prompt_text


@dataclass
class BreakerEntry:
    state: str = "CLOSED"  # CLOSED | OPEN | HALF-OPEN
    failures: int = 0
    opened_at: float = 0.0


class CircuitBreakerManager:
    """Per-provider 3-state circuit breaker (CLOSED -> OPEN -> HALF-OPEN)."""

    def __init__(self, failure_threshold: int = 5, cooldown_seconds: float = 30.0) -> None:
        self._threshold = failure_threshold
        self._cooldown = cooldown_seconds
        self._entries: Dict[str, BreakerEntry] = {
            "gemini": BreakerEntry(),
            "groq": BreakerEntry(),
        }

    def allow_request(self, provider: str) -> bool:
        entry = self._entries.setdefault(provider, BreakerEntry())
        if entry.state == "CLOSED":
            return True
        if entry.state == "OPEN":
            if (time.monotonic() - entry.opened_at) >= self._cooldown:
                entry.state = "HALF-OPEN"
                return True
            return False
        return True  # HALF-OPEN allows probe

    def record_success(self, provider: str) -> None:
        entry = self._entries.setdefault(provider, BreakerEntry())
        entry.state = "CLOSED"
        entry.failures = 0
        entry.opened_at = 0.0

    def record_failure(self, provider: str) -> None:
        entry = self._entries.setdefault(provider, BreakerEntry())
        if entry.state == "HALF-OPEN":
            entry.state = "OPEN"
            entry.opened_at = time.monotonic()
            return
        entry.failures += 1
        if entry.failures >= self._threshold:
            entry.state = "OPEN"
            entry.opened_at = time.monotonic()

    def snapshot(self) -> Dict[str, Dict[str, Any]]:
        now = time.monotonic()
        return {
            name: {
                "state": e.state,
                "failures": e.failures,
                "cooldown_remaining_s": max(0.0, round(self._cooldown - (now - e.opened_at), 1))
                if e.state == "OPEN"
                else 0.0,
            }
            for name, e in self._entries.items()
        }

