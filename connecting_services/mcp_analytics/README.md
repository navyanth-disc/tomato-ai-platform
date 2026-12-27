# `connecting_services/mcp_analytics/` — Bonus MCP Analytics Server

## Plain-English Purpose
This is the **voice/AI analytics plug** sitting on top of your Tomato AI Platform datastores (`Bonus +30 pts`). It lets an AI assistant (Claude, Antigravity, Cursor) answer live operational questions like:
- *"Which team spent the most yesterday?"*
- *"What is the p95 latency and cache hit rate for Support Team?"*
- *"Which provider has an open circuit breaker or high error rate?"*
- *"Did Prompt v2 beat v1 in the latest RAGAS eval?"*

## Where It Stands in the Architecture
- **Does NOT replace** `llm_gateway/`, `control_plane/`, `trace_pipeline/`, or `eval_runner/`.
- **Reads strictly from** `backend/datastores/` (**PostgreSQL**, **OpenSearch**, **Redis**).
- **Two Transports Supported:**
  1. **`stdio`** — Direct local connection from desktop AI clients.
  2. **Streamable HTTP / SSE (`/mcp` on `:8002`)** — Routed through `edge_nginx/mcp` with `X-Internal-Admin-Token` authentication so external `/v1/*` product agents cannot access platform-wide spend data.

## 6-Layer Structure
- `logic/` — Pure analytics formatters (top-N spend, p50/p95 summaries, shadow vs live diffs, A/B comparisons).
- `integration/` — Read-only `asyncpg`, `opensearch-py`, and `redis.asyncio` clients.
- `orchestration/` — `FastMCP` server registering the 5 read-only tools over `stdio` / HTTP `:8002`.
- `security/` — `X-Internal-Admin-Token` gate, parameterized `SELECT`-only queries, zero key-hash or PII exposure.
- `harness/` — Local MCP tool invocation tests.
- `skills/` — [SKILL.md](file:///Users/apple/Documents/TomatoAIplatform_theLLMgateway40teamshipon/connecting_services/mcp_analytics/skills/SKILL.md).

