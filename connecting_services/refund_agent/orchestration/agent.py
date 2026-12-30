"""
[ZONE: connecting_services | LAYER: orchestration] connecting_services/refund_agent/orchestration/agent.py
Role: M8 Reference App: LangGraph Refund-Resolution Agent routed exclusively through Gateway.
Pre-Flow (Upstream): CLI / eval invocation; provisions agent API key via POST /api/eval/team if needed.
Functional Flow (This File): Wires LangGraph StateGraph (MemorySaver + state_and_nodes.py + ToolNode) with ChatOpenAI pointed strictly at GATEWAY_BASE_URL (/v1).
Post-Flow (Downstream): All LLM calls pass through edge_nginx -> llm_gateway (:8000); tool calls hit Postgres via orders_tools.py.
"""

from __future__ import annotations

import asyncio
import os
from functools import partial

import asyncpg
import httpx
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, StateGraph
from langgraph.prebuilt import ToolNode

from connecting_services.refund_agent.integration.orders_tools import (
    DATABASE_URL,
    OrdersDB,
    build_agent_tools,
)
from connecting_services.refund_agent.logic.state_and_nodes import (
    RefundAgentState,
    call_gateway_model,
    should_continue,
)

GATEWAY_BASE_URL = os.getenv("GATEWAY_BASE_URL", "http://edge-nginx/v1")


async def _ensure_agent_api_key() -> str:
    existing = os.getenv("REFUND_AGENT_API_KEY", "")
    if existing:
        return existing
    eval_url = GATEWAY_BASE_URL.replace("/v1", "/api/eval/team")
    async with httpx.AsyncClient(timeout=5.0) as client:
        res = await client.post(
            eval_url,
            json={"rpm": 120, "budget_inr": 1000.0, "blocked_topics": ["politics"]},
        )
        res.raise_for_status()
        return str(res.json()["api_key"])


async def build_refund_graph(db: OrdersDB, api_key: str):
    """Build LangGraph StateGraph wired to Tomato LLM Gateway."""
    tools = build_agent_tools(db)
    llm = ChatOpenAI(
        model="auto",
        api_key=api_key,
        base_url=GATEWAY_BASE_URL,
        temperature=0.0,
    ).bind_tools(tools)

    builder = StateGraph(RefundAgentState)
    builder.add_node("agent", partial(call_gateway_model, llm_with_tools=llm))
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", should_continue)
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=MemorySaver())


async def run_demo() -> None:
    pg_pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=5)
    try:
        db = OrdersDB(pg_pool)
        api_key = await _ensure_agent_api_key()
        graph = await build_refund_graph(db, api_key)

        prompts = [
            "Hi! My phone is 9876543210. Order TMT-101 was 55 mins late—please check policy and issue a refund.",
            "Order TMT-102 was 10 mins late. Can I get a refund?",
        ]
        for idx, query in enumerate(prompts, start=1):
            result = await graph.ainvoke(
                {
                    "messages": [
                        SystemMessage(
                            content="You are Tomato Refund Resolution Agent. Always verify order details and refund policy via tools before answering."
                        ),
                        HumanMessage(content=query),
                    ]
                },
                config={"configurable": {"thread_id": f"m8-demo-{idx}"}, "recursion_limit": 8},
            )
            print(f"\n[Case {idx}] User: {query}")
            print(f"[Case {idx}] Agent: {result['messages'][-1].content}")
    finally:
        await pg_pool.close()


if __name__ == "__main__":
    asyncio.run(run_demo())

