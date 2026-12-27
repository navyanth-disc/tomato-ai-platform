"""Security guard for Bonus MCP Analytics Server (token/OAuth bearer check & read-only rules)."""

from __future__ import annotations

import hmac
from typing import Optional


def verify_mcp_access(
    expected_token: str,
    header_token: Optional[str] = None,
    bearer_auth: Optional[str] = None,
) -> bool:
    """Validate X-Internal-Admin-Token or Bearer token via constant-time compare."""
    candidate = header_token
    if not candidate and bearer_auth and bearer_auth.lower().startswith("bearer "):
        candidate = bearer_auth.split(" ", 1)[1].strip()
    if not candidate:
        return False
    return hmac.compare_digest(candidate, expected_token)

