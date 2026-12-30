"""
[ZONE: connecting_services | LAYER: security] connecting_services/refund_agent/security/policy_guard.py
Role: Security & deterministic business guardrails for M8 Refund Agent.
Pre-Flow (Upstream): Order record dictionary from OrdersDB.approve_refund in orders_tools.py.
Functional Flow (This File): Deterministically computes refund eligibility and INR amount from order_status, delivery_delay_mins, and customer_tier (never trusting LLM math).
Post-Flow (Downstream): Returns (eligible, refund_inr, policy_msg) to orders_tools.py before updating Postgres.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple


def evaluate_refund_eligibility(order: Dict[str, Any]) -> Tuple[bool, float, str]:
    """
    Deterministic Python policy check (never blindly trust LLM math):
    - Cancelled orders -> 100% refund
    - Delay >= 45 mins -> 100% refund (gold/vip) or 50% refund (standard)
    - Delay 30-44 mins -> 25% partial refund
    - Otherwise -> ineligible
    """
    status = str(order.get("order_status", ""))
    refund_status = str(order.get("refund_status", "none"))
    amount = float(order.get("amount_inr", 0.0))
    delay = int(order.get("delivery_delay_mins", 0))
    tier = str(order.get("customer_tier", "standard"))

    if refund_status == "approved" or status == "refunded":
        return False, 0.0, "Order has already been refunded."
    if status == "cancelled":
        return True, round(amount, 2), "Cancelled order is eligible for full refund."
    if delay >= 45:
        pct = 1.0 if tier in ("gold", "vip") else 0.5
        return True, round(amount * pct, 2), f"Delay of {delay} mins qualifies for {int(pct*100)}% refund ({tier} tier)."
    if delay >= 30:
        return True, round(amount * 0.25, 2), f"Delay of {delay} mins qualifies for 25% goodwill refund."
    return False, 0.0, f"Delay of {delay} mins is below the 30-minute threshold."

