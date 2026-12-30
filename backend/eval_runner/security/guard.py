"""
[ZONE: backend | LAYER: security] backend/eval_runner/security/guard.py
Role: Security guards for offline RAGAS Eval Runner (bounds dataset size & renders templates safely).
Pre-Flow (Upstream): Dataset items and Jinja prompt templates loaded in eval_runner/orchestration/runner.py.
Functional Flow (This File): Clamps dataset items to MAX_EVAL_ITEMS (50) and renders prompt templates via Jinja2 SandboxedEnvironment.
Post-Flow (Downstream): Bounded, safely rendered prompts passed to gateway_client.py.
"""

from __future__ import annotations

from typing import Any, Dict, List

from jinja2.sandbox import SandboxedEnvironment

MAX_EVAL_ITEMS = 50
_SANDBOX = SandboxedEnvironment(autoescape=False)


def clamp_eval_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return items[:MAX_EVAL_ITEMS]


def render_prompt(template_text: str, variables: Dict[str, Any]) -> str:
    return _SANDBOX.from_string(template_text).render(**variables)
