# Tomato AI Platform — Project Rules

## Project Identity
- Project: Tomato AI Platform (Internal LLM Gateway & LLMOps Control Plane)
- 4-Zone Architecture:
  1. `frontend/` — Pure Next.js/React Admin UI (zero backend imports, zero secrets, never reaches `backend/` directly).
  2. `gateway_services/` — `edge_nginx/` (`:80`), `bff_zod_barrier/` (TypeScript + Zod + CORS), and `llm_gateway/` (FastAPI `<50ms` hot path).
  3. `connecting_services/` — `shared_contracts/`, `trace_pipeline/` (Redis Streams → OpenSearch), `refund_agent/` (M8 LangGraph), `mcp_analytics/` (Bonus MCP).
  4. `backend/` — `control_plane/` (internal-only), `eval_runner/` (offline RAGAS), `datastores/` (Postgres, Redis, Qdrant, OpenSearch).

## Module Layer Rule
Every service directory separates code, docs, and rules into:
`logic/` | `integration/` | `orchestration/` | `security/` | `harness/` | `skills/`

## Stack & Safety Rules
- **Guardrails Brain (`.agents/guardrails/`):** Read `building_guardrails.md`, `door_guardrails.md`, and `open_source_suite.md` before modifying or adding any security/routing/agent guardrail.
- **PostgreSQL (`backend/datastores/postgres/init.sql`)** must pass `.agents/skills/database-schema-validator/scripts/validate_schema.py`.
- **Hot Path Budget:** Gateway overhead p95 `< 50 ms`; end hot path at `redis.xadd("tomato:traces", ...)`. Never block on OpenSearch, RAGAS, or heavy NLP.
- **PII Safety:** Scrub phone, email, Aadhaar, PAN (and Hindi PII) before provider calls, before cache storage, and before trace logging.

## References
- Guardrails registry: `.agents/guardrails/README.md`
- Architecture snapshot: `.agents/STATE.md`
- Action history: `.agents/CHANGELOG.md`
