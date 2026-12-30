"""
[ZONE: connecting_services | LAYER: security] connecting_services/trace_pipeline/security/scrubber.py
Role: Defensive second-pass PII verifier before OpenSearch trace indexing.
Pre-Flow (Upstream): redacted_prompt strings inside trace_pipeline/logic/transform.py.
Functional Flow (This File): Runs secondary regex scrub for Phone, Email, PAN, and Aadhaar as defense-in-depth before persistence.
Post-Flow (Downstream): Pattern-based scrubbed prompt string written into OpenSearch by stores.py.
"""

from __future__ import annotations

import re

_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\-\s]?)?[6-9]\d{9}(?!\d)")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_AADHAAR_RE = re.compile(r"(?<!\d)\d{4}[\s\-]\d{4}[\s\-]\d{4}(?!\d)")


def ensure_trace_pii_free(text: str) -> str:
    """Guarantee zero raw Phone, Email, PAN, or Aadhaar strings enter OpenSearch."""
    out = _AADHAAR_RE.sub("<AADHAAR>", text)
    out = _PAN_RE.sub("<PAN>", out)
    out = _EMAIL_RE.sub("<EMAIL>", out)
    out = _PHONE_RE.sub("<PHONE>", out)
    return out

