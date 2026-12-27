# Tomato AI Platform — Frame-by-Frame Walkthrough Guide

Every folder in this repository maps to one concrete runtime responsibility across the 4 buildings:

## Frame 1 — Zone 1: `frontend/` (Strict TypeScript React Admin UI)
- `frontend/tsconfig.json`, `frontend/package.json`, `frontend/next.config.ts` — Enforces `strict: true`, `allowJs: false`, security headers, and `/api/bff/*` rewrites (`vercel.json` ready for separate Vercel deployment).
- `frontend/security/displayGuard.ts` — Masks secret prefixes and sanitizes displayed trace strings.
- `frontend/orchestration/uiStore.ts` & `Providers.tsx` — Zustand store for client UI state (`activeTab`, `selectedTeamFilter`) + TanStack Query provider.
- `frontend/integration/useTomatoHooks.ts` — Custom React hooks (`useOverviewMetrics`, `useTeams`, `useCreateTeam`, `usePrompts`, `usePromotePrompt`, `useEvals`, `useTriggerEval`, `useTraces`, `useExperiments`, `useOrders`) calling **only** `/api/bff/*`.
- `frontend/logic/ui.tsx` & `AdminDashboard.tsx` — shadcn/ui components (`Card`, `Badge`, `Button`) rendering M7 Observability, G1 Teams/Budgets, M6 Prompts/RAGAS Evals, Live Traces, and M8 Orders.

## Frame 2 — Zone 2: `gateway_services/` (Security Gate & `< 50 ms` Hot Path)
- `gateway_services/edge_nginx/nginx.conf` — Port `:80` reverse proxy blocking `/internal/*` (`403`), capping bodies (`2m`), and disabling buffering (`proxy_buffering off`) on `/v1/*` and `/mcp`.
- `gateway_services/bff_zod_barrier/` — TypeScript Hono server (`:3001`) enforcing CORS (`security/barrier.ts`), Zod `.strict()` validation (`logic/schemas.ts`), outbound error stripping, and `X-Internal-Admin-Token` forwarding (`integration/controlPlaneClient.ts`, `orchestration/server.ts`).
- `gateway_services/llm_gateway/` — FastAPI hot path (`:8000`):
  - `security/guardrails.py`: SHA-256 Bearer auth, Redis sliding-window `ZSET` RPM (`429`), INR/token budgets (`429`), Indian + Hindi PII scrubbing (Phone, Email, Aadhaar Verhoeff, PAN, Devanagari cues), `blocked_topics`, and `jsonschema` validation.
  - `logic/routing_and_cache.py`: `cheapest`/`fastest`/`best_quality` routing (handles `"model": "auto"`), Bonus A/B split, `X-Tomato-Chaos` parser, 3-state Circuit Breaker (`CLOSED → OPEN → HALF-OPEN`), and L1 cache keys + `tools`/temperature bypass rules.
  - `integration/providers_and_stores.py`: Pre-heated `httpx` Gemini & Groq adapters (`stream_options.include_usage=True`, `finish_reason` tool-call normalization) + Qdrant `team_id`-isolated semantic cache.
  - `orchestration/app.py` & `visualizer.py`: `lifespan` pre-heating, `/v1/chat/completions`, `/api/eval/*`, G3 async shadow clone, `redis.xadd("tomato:traces", ...)` hot-path exit, and live `/visualize` backend telemetry UI.

## Frame 3 — Zone 3: `connecting_services/` (Bridges, Async Queue, M8 Agent, Bonus MCP)
- `connecting_services/shared_contracts/models.json` — Canonical provider catalog & INR per-1M pricing.
- `connecting_services/trace_pipeline/` — `XREADGROUP` consumer (`orchestration/worker.py`) → 2nd-pass PII scrub (`security/scrubber.py`) → typed OpenSearch docs (`logic/transform.py`) → OpenSearch bulk write + Postgres ledger sync (`integration/stores.py`) → `XACK`.
- `connecting_services/refund_agent/` — M8 LangGraph `StateGraph` (`logic/state_and_nodes.py`, `orchestration/agent.py`), parameterized Postgres `orders` tools (`integration/orders_tools.py`), deterministic refund caps (`security/policy_guard.py`), routed exclusively through `edge-nginx/v1`.
- `connecting_services/mcp_analytics/` — Bonus `FastMCP` server (`orchestration/server.py`) with 5 read-only tools, 2 MCP resources (`tomato://teams/budgets`, `tomato://prompts/active`), 1 prompt (`daily_spend_audit`), and constant-time token guard (`security/guard.py`).

## Frame 4 — Zone 4: `backend/` (Control Plane, RAGAS Eval Lab & Datastores)
- `backend/control_plane/` — Internal-only FastAPI (`:8001`), constant-time `X-Internal-Admin-Token` & Jinja2 `SandboxedEnvironment` (`security/auth.py`), parameterized Postgres CRUD + Redis hot-sync (`integration/postgres_repo.py`), OpenSearch p50/p95/spend/shadow/A-B aggregations (`integration/opensearch_reader.py`).
- `backend/eval_runner/` — Offline `(Prompt v1 vs v2) × (Model A vs B)` runner (`orchestration/runner.py`, `integration/gateway_client.py`) scoring RAGAS / deterministic F1 accuracy, latency percentiles, and INR cost (`logic/scoring.py`) with quota bounds (`security/guard.py`).
- `backend/datastores/` — PostgreSQL schema (`postgres/init.sql`), OpenSearch mapping (`opensearch/traces_mapping.json`).

## Frame 5 — Verification, Pen-Testing & Load Suite (`tests/` & `.github/workflows/ci.yml`)
- `tests/contract/test_gateway_and_pentest.py` — 8 tests covering PII, blocked topics, schema validation, circuit breaker states, cache team isolation & bypass, Control Plane `403` & key hashing & SSTI sandbox, M8 refund policy, RAGAS/F1 scoring, and full Gateway E2E (`401`, `/api/eval/*`, chaos failover, `429` RPM, SSE streaming).
- `tests/load/load_test_sse.py` — 50 concurrent SSE streams proving `< 50 ms` p95 gateway overhead (`p50=19.62ms`, `p95=28.53ms`).

