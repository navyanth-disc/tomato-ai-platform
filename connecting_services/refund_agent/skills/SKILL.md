---
name: refund-agent-m8
description: Rules for the M8 LangGraph Refund-Resolution Agent routed exclusively through the gateway.
---
# M8 Refund Agent Rules
1. `logic/`: LangGraph `TypedDict` state, refund eligibility rules, and node functions.
2. `integration/`: `ChatOpenAI(base_url="http://edge-nginx/v1", api_key=...)` + Postgres `orders` DB lookup/refund tools.
3. `orchestration/`: `StateGraph` wiring & conversation runner.
4. `security/`: Never call LLM providers directly (all traffic must traverse `gateway_services`); parameterize all SQL queries.
5. `harness/`: Sample refund scenarios (delayed order, VIP cancellation, PII-containing query, chaos failover).

