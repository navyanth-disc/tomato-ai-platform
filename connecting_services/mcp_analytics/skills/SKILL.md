---
name: mcp-analytics-bonus
description: Rules for the read-only Bonus MCP server querying platform spend and trace analytics.
---
# MCP Analytics Rules
1. `logic/`: Pure aggregation & formatting helpers for spend, p50/p95 latency, provider error rates, G3 shadow reports, Bonus A/B metrics, and M6 eval runs.
2. `integration/`: Read-only `asyncpg`, `opensearch-py`, and `redis.asyncio` connections.
3. `orchestration/`: `FastMCP` exposing 5 read-only tools (`get_top_spending_teams`, `get_team_metrics`, `get_provider_health`, `get_ab_and_shadow_report`, `get_eval_comparison`) over `stdio` and Streamable HTTP `:8002` (`/mcp`).
4. `security/`: Enforce `X-Internal-Admin-Token` on HTTP `/mcp`, allow `SELECT`/read queries only, never expose `api_keys.key_hash` or unredacted PII.
5. `harness/`: Automated MCP tool smoke tests verifying answers against seeded OpenSearch/Postgres fixtures.
