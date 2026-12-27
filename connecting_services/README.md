# Zone 3: `connecting_services/` (The Bridges, Queues & Live Agents)

## Plain-English Purpose
These services **connect** the parts together cleanly without ever slowing down live user requests:

1. **`shared_contracts/`:**
   - The "dictionary" agreed upon by TypeScript (`frontend/`, `bff_zod_barrier/`) and Python (`llm_gateway/`, `backend/`) so request/response shapes never mismatch.

2. **`trace_pipeline/` (M7 Async Conveyor Belt):**
   - Reads trace receipts from **Redis Streams** (`XREADGROUP`) in the background, verifies zero PII remains, bulk-writes to **OpenSearch**, and marks done (`XACK`).
   - Because this runs asynchronously *after* the gateway responds (`XADD`), slow database writes never delay live AI answers.

3. **`refund_agent/` (M8 Proof-of-Concept Customer Agent):**
   - A real **LangGraph** refund-resolution agent with tools querying the mock `orders` table in Postgres.
   - Talks to LLMs **only** through `gateway_services/edge_nginx` (`/v1/chat/completions`), proving PII scrubbing, chaos failover, and trace visibility end-to-end.

4. **`mcp_analytics/` (Bonus MCP Server):**
   - Read-only `FastMCP` server (`stdio` + HTTP `/mcp` `:8002` behind `edge_nginx`) over Postgres, OpenSearch, and Redis so humans/AI clients can ask *"Which team spent the most yesterday?"*. See [mcp_analytics/README.md](file:///Users/apple/Documents/TomatoAIplatform_theLLMgateway40teamshipon/connecting_services/mcp_analytics/README.md).

