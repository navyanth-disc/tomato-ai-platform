# Door Guardrails (Every Boundary Between the 4 Buildings)

Nothing crosses from one building to another without passing a dedicated checkpoint:

```text
  [1. frontend/]
        │
        │  DOOR 1: Nginx Edge + CORS + Zod BFF
        │  • Origin allowlist, 2MB payload cap, /internal/* -> 403
        │  • Zod .strict() input validation + outbound error/field stripping
        ▼
  [2. gateway_services/bff_zod_barrier/]
        │
        │  DOOR 2: Private `internal` Network + Admin Token
        │  • `frontend/` is on `frontend_dmz` only (cannot resolve backend DNS)
        │  • `X-Internal-Admin-Token` verified via hmac.compare_digest()
        ▼
  [4. backend/control_plane/] ◀──(syncs hot config/prompts to Redis)──┐
                                                                      │
  [Teams / 3. connecting_services/refund_agent / 4. eval_runner]      │
        │                                                             │
        │  DOOR 3: Nginx /v1/* + FastAPI LLM Gateway                  │
        │  • Bearer SHA-256 auth -> Redis RPM 429 -> INR Budget       │
        │  • PII scrub (Phone/Email/Aadhaar/PAN/Hindi) + Topic Block  │
        │  • Team-isolated Cache -> Circuit Breaker -> JSON Repair    │
        ▼                                                             │
  [External LLM Providers: Gemini / Groq]                             │
        │                                                             │
        │  DOOR 4: Hot-Path Exit (Redis Streams `XADD`, < 1 ms)       │
        │  • Only pre-scrubbed trace payloads leave the hot path      │
        ▼                                                             │
  [3. connecting_services/trace_pipeline/]                            │
        │                                                             │
        │  DOOR 5: Worker Storage Gate (`XREADGROUP` -> `XACK`)       │
        │  • 2nd-pass PII verify -> OpenSearch bulk write -> XACK     │
        ▼                                                             │
  [4. backend/datastores/opensearch] ─────────────────────────────────┘

  [Developer / AI Client]
        │
        │  DOOR 6: Bonus MCP Analytics Gate (`stdio` or `edge_nginx /mcp` -> `:8002`)
        │  • Requires `X-Internal-Admin-Token` on HTTP `/mcp` (blocked from `/v1/*` keys)
        │  • Read-only parameterized `SELECT`/search queries over Postgres/OpenSearch/Redis
        ▼
  [3. connecting_services/mcp_analytics/]
```

## Golden Non-Bypass Rules
1. **`frontend/` → `backend/` Direct Call:** Forbidden & blocked by Docker network isolation (`frontend_dmz` vs `internal`).
2. **Agents / Evals → LLM Providers Direct Call:** Forbidden. `refund_agent/` and `eval_runner/` must route through `edge-nginx/v1` so budgets, PII scrubbing, and traces apply uniformly.
3. **Gateway → OpenSearch Synchronous Write:** Forbidden. Hot path ends at `redis.xadd("tomato:traces", ...)`.
4. **MCP Mutations / PII Leakage:** Forbidden. `mcp_analytics/` is strictly read-only and never returns `api_keys.key_hash` or unredacted PII.

