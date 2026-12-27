# `connecting_services/refund_agent/` — M8 LangGraph Refund-Resolution Agent

- `security/policy_guard.py`: Deterministic Python refund eligibility & INR caps (`evaluate_refund_eligibility`).
- `integration/orders_tools.py`: Parameterized Postgres `orders` DB tools (`lookup_order`, `check_refund_policy`, `issue_refund`).
- `logic/state_and_nodes.py`: LangGraph `RefundAgentState` (`add_messages`), `call_gateway_model`, and `should_continue` conditional edge.
- `orchestration/agent.py`: `StateGraph` wired with `MemorySaver` (`recursion_limit=8`), routing 100% of LLM calls through `edge-nginx/v1`.

