"""LangGraph TypedDict state and node definitions following langgraph-agent-scaffold skill."""

from __future__ import annotations

from typing import Annotated, Any, Dict, TypedDict

from langgraph.graph.message import add_messages


class RefundAgentState(TypedDict):
    messages: Annotated[list, add_messages]


def should_continue(state: RefundAgentState) -> str:
    """Conditional edge: route to 'tools' if the LLM returned tool_calls, else END."""
    last = state["messages"][-1]
    tool_calls = getattr(last, "tool_calls", None)
    if tool_calls:
        return "tools"
    return "__end__"


async def call_gateway_model(state: RefundAgentState, llm_with_tools: Any) -> Dict[str, Any]:
    """Invoke LLM strictly via Tomato Gateway and return partial state update."""
    response = await llm_with_tools.ainvoke(state["messages"])
    return {"messages": [response]}

