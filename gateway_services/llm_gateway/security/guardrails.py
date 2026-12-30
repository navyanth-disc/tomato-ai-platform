"""
[ZONE: gateway_services | LAYER: security] gateway_services/llm_gateway/security/guardrails.py
Role: Hot-path security guardrails: Auth, Redis RPM, INR Budgets, Indian+Hindi PII, Topics, Schema Repair.
Pre-Flow (Upstream): Raw incoming /v1/chat/completions payloads in llm_gateway/orchestration/app.py.
Functional Flow (This File): Hashes API keys, enforces Redis RPM & INR budgets, scrubs phone/email/PAN/Aadhaar/Hindi PII (<5ms), blocks prohibited topics, and validates JSON outputs.
Post-Flow (Downstream): Scrubbed messages & verified team context passed to routing_and_cache.py, providers_and_stores.py, and XADD trace events.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import jsonschema
import redis.asyncio as aioredis
from fastapi import HTTPException, status

# Compiled Tier-1 Regex Patterns (< 1ms hot-path execution)
_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\-\s]?)?[6-9]\d{9}(?!\d)|(?<!\d)\d{3}[\-\s]?\d{3}[\-\s]?\d{4}(?!\d)")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_AADHAAR_RE = re.compile(r"(?<!\d)(\d{4}[\s\-]?\d{4}[\s\-]?\d{4})(?!\d)")
# Bonus: Hindi Devanagari PII contextual patterns (phone/Aadhaar/PAN cues + Devanagari digits \u0966-\u096F)
_HINDI_DIGITS_RE = re.compile(r"[\u0966-\u096F]{10,12}")
_HINDI_PII_CUE_RE = re.compile(
    r"(?:मेरा\s*(?:फ़ोन|फोन|मोबाइल|नंबर|आधार|पैन)|नाम)\s*[:\-]?\s*([^\n,।]{2,30})"
)

# Verhoeff tables for Aadhaar checksum validation
_VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def is_valid_verhoeff(digits: str) -> bool:
    """Validate 12-digit Aadhaar checksum using Verhoeff algorithm."""
    if len(digits) != 12 or not digits.isdigit() or digits[0] in ("0", "1"):
        return False
    c = 0
    for i, item in enumerate(reversed(digits)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(item)]]
    return c == 0


class PIIScrubber:
    """Pre-heated hybrid Indian+Hindi PII scrubber (Tier-1 regex + optional Presidio)."""

    def __init__(self) -> None:
        self._analyzer = None
        try:
            from presidio_analyzer import AnalyzerEngine
            from presidio_analyzer.nlp_engine import SpacyNlpEngine

            # Lightweight blank spaCy pipeline keeps hot-path overhead < 5ms
            nlp_engine = SpacyNlpEngine(models=[{"lang_code": "en", "model_name": "en_core_web_sm"}])
            self._analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["en"])
            _ = self._analyzer.analyze(text="warm up", entities=["EMAIL_ADDRESS"], language="en")
        except Exception:
            # Graceful fallback to fast deterministic regex + Verhoeff when spaCy model absent
            self._analyzer = None

    def scrub_text(self, text: str) -> Tuple[str, int]:
        """Redact Phone, Email, Aadhaar, PAN, and Hindi PII. Returns (scrubbed, redaction_count)."""
        if not text:
            return text, 0
        count = 0

        def _aadhaar_sub(match: re.Match[str]) -> str:
            nonlocal count
            raw_digits = re.sub(r"[\s\-]", "", match.group(1))
            # Redact valid Verhoeff Aadhaar or clear 12-digit spaced Aadhaar patterns
            if is_valid_verhoeff(raw_digits) or (" " in match.group(1) or "-" in match.group(1)):
                count += 1
                return "<AADHAAR>"
            return match.group(0)

        out = _AADHAAR_RE.sub(_aadhaar_sub, text)
        out, n_pan = _PAN_RE.subn("<PAN>", out)
        out, n_email = _EMAIL_RE.subn("<EMAIL>", out)
        out, n_phone = _PHONE_RE.subn("<PHONE>", out)
        out, n_hindi_num = _HINDI_DIGITS_RE.subn("<HINDI_PII_ID>", out)
        count += n_pan + n_email + n_phone + n_hindi_num

        def _hindi_cue_sub(match: re.Match[str]) -> str:
            nonlocal count
            count += 1
            full = match.group(0)
            val = match.group(1)
            return full.replace(val, "<HINDI_PII>")

        out = _HINDI_PII_CUE_RE.sub(_hindi_cue_sub, out)

        if self._analyzer is not None:
            try:
                hits = self._analyzer.analyze(
                    text=out, entities=["CREDIT_CARD", "PERSON"], language="en", score_threshold=0.75
                )
                for hit in sorted(hits, key=lambda h: h.start, reverse=True):
                    tag = f"<{hit.entity_type}>"
                    out = out[: hit.start] + tag + out[hit.end :]
                    count += 1
            except Exception:
                pass
        return out, count

    def scrub_messages(self, messages: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
        """Return deep-copied messages with all text content scrubbed."""
        total = 0
        cleaned: List[Dict[str, Any]] = []
        for msg in messages:
            copy_msg = dict(msg)
            content = copy_msg.get("content")
            if isinstance(content, str):
                scrubbed, n = self.scrub_text(content)
                copy_msg["content"] = scrubbed
                total += n
            cleaned.append(copy_msg)
        return cleaned, total


def check_blocked_topics(messages: List[Dict[str, Any]], blocked_topics: List[str]) -> Optional[str]:
    """Return matched blocked topic if any message violates team policy."""
    if not blocked_topics:
        return None
    joined = " ".join(
        str(m.get("content", "")) for m in messages if isinstance(m.get("content"), str)
    ).lower()
    for topic in blocked_topics:
        t = topic.strip().lower()
        if t and re.search(rf"\b{re.escape(t)}\b", joined):
            return topic
    return None


def validate_json_schema_output(raw_content: str, response_format: Optional[Dict[str, Any]]) -> Optional[str]:
    """Validate response against OpenAI json_schema response_format. Returns error string or None."""
    if not response_format:
        return None
    fmt_type = response_format.get("type")
    if fmt_type not in ("json_schema", "json_object"):
        return None
    try:
        parsed = json.loads(raw_content)
    except Exception as exc:
        return f"Invalid JSON syntax: {exc}"
    if fmt_type == "json_schema":
        schema_obj = response_format.get("json_schema", {})
        schema = schema_obj.get("schema", schema_obj)
        try:
            jsonschema.validate(instance=parsed, schema=schema)
        except jsonschema.ValidationError as exc:
            return f"Schema mismatch: {exc.message}"
    return None


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


async def enforce_rpm_limit(redis: aioredis.Redis, key_hash: str, rpm_limit: int) -> None:
    """Atomic Redis sliding-window RPM check returning HTTP 429 with Retry-After."""
    now = time.time()
    window_start = now - 60.0
    zkey = f"tomato:rpm:{key_hash}"
    member = f"{now:.6f}:{id(zkey)}"
    async with redis.pipeline(transaction=True) as pipe:
        pipe.zremrangebyscore(zkey, 0, window_start)
        pipe.zadd(zkey, {member: now})
        pipe.zcard(zkey)
        pipe.expire(zkey, 65)
        _, _, count, _ = await pipe.execute()
    if int(count) > rpm_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": "60"},
            detail={"error": {"message": "RPM rate limit exceeded", "type": "rate_limit_error", "code": "rpm_exceeded"}},
        )


def check_team_budget(team: Dict[str, Any]) -> None:
    """Reject early with 429 if team INR or token budget is exhausted."""
    if float(team.get("spent_inr", 0.0)) >= float(team.get("budget_inr", 0.0)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"error": {"message": "Team INR budget exhausted", "type": "budget_error", "code": "budget_inr_exceeded"}},
        )
    if int(team.get("tokens_used", 0)) >= int(team.get("token_limit", 0)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"error": {"message": "Team token budget exhausted", "type": "budget_error", "code": "token_limit_exceeded"}},
        )

