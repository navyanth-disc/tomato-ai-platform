"""
[ZONE: connecting_services | LAYER: integration] connecting_services/refund_agent/integration/orders_tools.py
Role: Parameterized Postgres orders repository & LangChain tools for M8 Refund Agent.
Pre-Flow (Upstream): Tool calls dispatched by LangGraph ToolNode in connecting_services/refund_agent/orchestration/agent.py.
Functional Flow (This File): Queries PostgreSQL orders table, checks deterministic eligibility via policy_guard.py, and approves/updates refunds.
Post-Flow (Downstream): ToolMessage results fed back into RefundAgentState in state_and_nodes.py and Postgres orders table.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

import asyncpg
from langchain_core.tools import tool

from connecting_services.refund_agent.security.policy_guard import evaluate_refund_eligibility

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://tomato:tomato_dev_password@postgres:5432/tomato_ai"
).replace("postgresql+asyncpg://", "postgresql://")


class OrdersDB:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def get_order(self, order_code: str) -> Dict[str, Any]:
        row = await self._pool.fetchrow(
            """
            SELECT order_code, customer_name, customer_tier, item_summary,
                   amount_inr::float, order_status, delivery_delay_mins, refund_status, refund_reason
            FROM orders WHERE UPPER(order_code) = UPPER($1)
            """,
            order_code.strip(),
        )
        if not row:
            return {"found": False, "order_code": order_code}
        return {"found": True, **dict(row)}

    async def approve_refund(self, order_code: str, reason: str) -> Dict[str, Any]:
        order = await self.get_order(order_code)
        if not order.get("found"):
            return {"success": False, "error": f"Order {order_code} not found"}
        eligible, refund_inr, policy_msg = evaluate_refund_eligibility(order)
        if not eligible:
            await self._pool.execute(
                "UPDATE orders SET refund_status = 'rejected', refund_reason = $2 WHERE UPPER(order_code) = UPPER($1)",
                order_code,
                policy_msg,
            )
            return {"success": False, "eligible": False, "refund_inr": 0.0, "reason": policy_msg}

        await self._pool.execute(
            """
            UPDATE orders
            SET refund_status = 'approved', order_status = 'refunded', refund_reason = $2
            WHERE UPPER(order_code) = UPPER($1)
            """,
            order_code,
            f"{policy_msg} | User reason: {reason[:120]}",
        )
        return {"success": True, "eligible": True, "refund_inr": refund_inr, "message": policy_msg}


def build_agent_tools(db: OrdersDB) -> List[Any]:
    """Create LangChain tools bound to parameterized Postgres operations."""

    @tool
    async def lookup_order(order_code: str) -> Dict[str, Any]:
        """Look up a Tomato order by its order code (e.g. TMT-101)."""
        return await db.get_order(order_code)

    @tool
    async def check_refund_policy(order_code: str) -> Dict[str, Any]:
        """Evaluate Tomato refund eligibility and exact INR refund cap for an order code."""
        order = await db.get_order(order_code)
        if not order.get("found"):
            return {"found": False, "eligible": False, "message": "Order not found"}
        eligible, amount_inr, msg = evaluate_refund_eligibility(order)
        return {"found": True, "eligible": eligible, "max_refund_inr": amount_inr, "policy": msg}

    @tool
    async def issue_refund(order_code: str, reason: str) -> Dict[str, Any]:
        """Issue an approved refund in the Tomato orders database if policy allows."""
        return await db.approve_refund(order_code, reason)

    return [lookup_order, check_refund_policy, issue_refund]

