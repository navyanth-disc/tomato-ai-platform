"""Security guards for offline RAGAS Eval Runner (bounds dataset size & renders templates safely)."""

from __future__ import annotations

from typing import Any, Dict, List

from jinja2.sandbox import SandboxedEnvironment

MAX_EVAL_ITEMS = 50
_SANDBOX = SandboxedEnvironment(autoescape=False)


def clamp_eval_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return items[:MAX_EVAL_ITEMS]


def render_prompt(template_text: str, variables: Dict[str, Any]) -> str:
    return _SANDBOX.from_string(template_text).render(**variables)
