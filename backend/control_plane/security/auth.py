"""
[ZONE: backend | LAYER: security] backend/control_plane/security/auth.py
Role: Security utilities for Control Plane: internal token check, key hashing, sandboxed templates.
Pre-Flow (Upstream): FastAPI dependency require_admin and key/prompt handlers in control_plane/orchestration/main.py.
Functional Flow (This File): Verifies X-Internal-Admin-Token (constant-time), generates/hashes tmt_live_ API keys, and renders prompts via Jinja2 SandboxedEnvironment.
Post-Flow (Downstream): Authorizes main.py routes and passes sha256 key_hash to postgres_repo.py.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Dict, Optional, Tuple

from fastapi import Header, HTTPException, status
from jinja2.sandbox import SandboxedEnvironment

_SANDBOX_ENV = SandboxedEnvironment(autoescape=False)


def verify_internal_token(
    expected_token: str,
    provided_token: Optional[str] = Header(default=None, alias="X-Internal-Admin-Token"),
) -> None:
    """Reject requests without a constant-time matching X-Internal-Admin-Token."""
    if not provided_token or not hmac.compare_digest(provided_token, expected_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: invalid internal admin token",
        )


def generate_api_key(prefix: str = "tmt_live_") -> Tuple[str, str, str]:
    """Generate (plaintext_key, key_prefix, sha256_hash). Never persist plaintext_key."""
    raw = f"{prefix}{secrets.token_urlsafe(24)}"
    key_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw, raw[:14], key_hash


def hash_api_key(raw_key: str) -> str:
    """Compute SHA-256 hex digest of an API key."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def render_sandboxed_template(template_text: str, variables: Dict[str, object]) -> str:
    """Safely render prompt templates using Jinja2 SandboxedEnvironment."""
    tmpl = _SANDBOX_ENV.from_string(template_text)
    return tmpl.render(**variables)

