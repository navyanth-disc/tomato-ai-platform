# Technical Requirements Document (TRD) — Tomato AI Platform

**Version:** 1.0  
**Architecture Style:** Single MIT Public Repo · 4 Isolated Zones · 6-Layer Per-Module Structure

---

## 1. 4-Zone System Architecture & Network Topology

```text
  [Browser / Developer]                      [40 Teams / M8 Refund Agent / Grader]
            │                                                  │
            ▼                                                  ▼
  ┌──────────────────────────────────────────────────────────────────────────────┐
  │ ZONE 2: gateway_services/                                                    │
  │  • edge_nginx/ (:80)  ──▶ /internal/* => 403                                 │
  │      ├── "/"           ──▶ [ZONE 1: frontend/ (:3000) on `frontend_dmz`]     │
  │      ├── "/api/bff/*"  ──▶ bff_zod_barrier/ (:3001, TS + Zod + CORS)         │
  │      ├── "/mcp"        ──▶ [ZONE 3: mcp_analytics/ (:8002, Admin Token)]     │
  │      └── "/v1/*, /api/eval/*" ──▶ llm_gateway/ (:8000, FastAPI Hot Path)     │
  └──────────────────────────┬──────────────────────────────┬────────────────────┘
                             │ (X-Internal-Admin-Token)     │ (XADD < 1 ms)
                             ▼                              ▼
  ┌──────────────────────────────────────┐   ┌───────────────────────────────────┐
  │ ZONE 4: backend/ (`internal` only)   │   │ ZONE 3: connecting_services/      │
  │  • control_plane/ (:8001)            │   │  • shared_contracts/              │
  │  • eval_runner/ (RAGAS offline)      │   │  • trace_pipeline/ (XREADGROUP)   │
  │  • datastores/:                      │   │  • refund_agent/ (M8 LangGraph)   │
  │     - PostgreSQL (source of truth)   │   │  • mcp_analytics/ (Bonus MCP)     │
  │     - Redis (limits, cache, streams) │   └───────────────────────────────────┘
  │     - Qdrant (semantic cache)        │
  │     - OpenSearch (async traces)      │
  └──────────────────────────────────────┘
```

### Network Isolation (`docker-compose.yml`)
- `frontend_dmz`: Contains `frontend` and `edge-nginx`. `frontend` cannot resolve `control-plane`, `postgres`, `redis`, `qdrant`, or `opensearch`.
- `internal`: Contains `edge-nginx`, `bff-barrier`, `llm-gateway`, `control-plane`, `eval-runner`, `trace-pipeline`, `refund-agent`, `mcp-analytics`, and all 4 datastores.
- `edge`: Exposes `edge-nginx:80` only.

### Standard 6-Layer Module Convention
Every service directory separates concerns into:
`logic/` (pure rules) · `integration/` (DB/HTTP clients) · `orchestration/` (apps/workers/graphs) · `security/` (auth/PII/Zod/guardrails) · `harness/` (tests/chaos/load) · `skills/` (`SKILL.md`).

---

## 2. Exact API & Contract Specifications

### 2.1 Grader Hooks (Active when `ENABLE_EVAL_HOOKS=true`)
- `POST /api/eval/team`
  - **Request:** `{"rpm": int?, "budget_inr": float?, "blocked_topics": list[str]?}`
  - **Response (`201`/`200`):** `{"api_key": "<plaintext_key_returned_once>"}`
  - Stores `SHA-256(api_key)` in Postgres `api_keys` and syncs hot config to Redis.
- `GET /api/eval/providers`
  - **Response (`200`):** `{"providers": ["gemini", "groq"]}` (exact names accepted by `X-Tomato-Chaos`).

### 2.2 Hot Path (`POST /v1/chat/completions`)
- **Headers:** `Authorization: Bearer <key>`, optional `X-Tomato-Chaos: fail-provider=<name>`.
- **Payload:** OpenAI-compatible `model` (including `"auto"` or unknown strings), `messages`, `stream` (`true`/`false`), `tools`, `tool_choice`, `temperature`, `response_format` (`json_schema`), optional `metadata.prompt_name` / `metadata.prompt_vars`.
- **Upstream Injection & Normalization:**
  - Always inject `stream_options={"include_usage": True}` on streamed provider requests so `M3` accounting captures exact provider tokens.
  - Gemini OpenAI-compat quirk fix: if `delta.tool_calls` appeared in a stream, normalize final `finish_reason` to `"tool_calls"`.
  - SSE headers: `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`. Never enable gzip on `/v1/*`.

---

## 3. Hot-Path Execution Pipeline (`< 50 ms` Overhead Budget)

1. **Auth (`~0.5 ms`):** `SHA-256` lookup in Redis (`key:<hash>` → fallback to Postgres on cold miss). Invalid/revoked → `401`.
2. **Sliding-Window RPM (`~1 ms`):** Redis `ZSET` / Lua atomic check per `api_key`. Exceeded → `429` with `Retry-After`.
3. **Budget Pre-Check (`~0.5 ms`):** Verify `spent_inr < budget_inr` and `tokens_used < token_limit`. Exhausted → `429`.
4. **Input Guardrails (`~2–5 ms`):**
   - Pre-heated Presidio (`spacy.blank("en")`) + compiled regex/Verhoeff recognizers redact Phone, Email, Aadhaar, PAN, and Hindi PII.
   - Check scrubbed prompt against team `blocked_topics` → reject on match (`403`/`400`).
5. **L1/L2 Semantic Cache (`~1 ms` L1 / `~10 ms` L2):**
   - **Bypass** if `tools` is non-empty or `temperature > 0.3`.
   - **L1 (Redis):** Exact `SHA-256(team_id + model_or_policy + prompt_version + schema_hash + scrubbed_prompt)`.
   - **L2 (Qdrant):** Pre-heated `fastembed` (`BAAI/bge-small-en-v1.5` ONNX quantized) cosine search filtered strictly by `team_id`, `policy_key`, `prompt_version`, `schema_hash`, and `expires_at > now`. Match `>= team.cache_similarity_threshold` → return cached response (`₹0`).
6. **Policy Router, A/B Split, Circuit Breaker, Fallback & Shadow Dispatch:**
   - **A/B Routing (Bonus):** If `teams.ab_config.enabled` is true, deterministically/randomly split live traffic between `variant_a` and `variant_b` by `split_b_percent` and stamp `ab_variant` (`"A"` or `"B"`) on the trace.
   - **Policy Routing:** Resolve candidate chain by `cheapest` / `fastest` / `best_quality` (and `"auto"`).
   - Skip any provider matching `X-Tomato-Chaos: fail-provider=<name>` (simulated failure for that request) or whose Circuit Breaker is `OPEN`.
   - **Breaker State Machine:** `CLOSED` → `OPEN` (after `N=5` consecutive `429`/`5xx`/timeout failures, cooldown `30s`) → `HALF-OPEN` (1 probe request → `CLOSED` on success, `OPEN` on failure).
   - Reuse pre-heated `httpx.AsyncClient` pool (`connect=3s`, `read=30s`).
   - **Shadow Traffic (G3):** If `teams.shadow_config.enabled` is true, sample requests at `sample_rate` and schedule an asynchronous background call (`asyncio.create_task`) to `candidate_model` **off** the critical response path, tagging its trace with `is_shadow=true` and `parent_trace_id`.
7. **Output JSON Schema Repair (`M5`):**
   - If `response_format` specifies `json_schema`, validate with `jsonschema`. On failure, issue **at most 1** repair retry with the validation error.
8. **Budget Accounting & End of Hot Path:**
   - Atomically update `spent_inr` (`INCRBYFLOAT`) and `tokens_used` in Redis using exact provider token counts (`tiktoken` fallback only on aborted stream).
   - Inside `try ... finally:`, execute `await redis.xadd("tomato:traces", scrubbed_trace_payload)` (`< 1 ms`, carrying `is_shadow`, `parent_trace_id`, `ab_variant`). **Hot path ends here.**

---

## 4. Async Pipelines & Offline Services

- **`connecting_services/trace_pipeline/` (`M7`, `G3`, `Bonus`):** Consumes `tomato:traces` in batches via `XREADGROUP` (`trace-workers`), runs second-pass PII check, bulk-indexes into OpenSearch `tomato-traces` (`backend/datastores/opensearch/traces_mapping.json`), syncs Postgres team usage ledger, and calls `XACK` only after persistence succeeds. Separates live metrics (`is_shadow=false`) from G3 shadow comparison reports (`parent_trace_id`) and Bonus online A/B metrics (`ab_variant`).
- **`backend/eval_runner/` (`M6`):** Executes dataset rows across `(prompt v1, v2) × (gemini, groq)` through `edge-nginx/v1`, scores accuracy with **RAGAS** (`AnswerCorrectness`, `SemanticSimilarity`) + deterministic checks, computes p50/p95 latency & `₹` cost, and saves results to Postgres `eval_runs`. Promoting a version updates Postgres + Redis immediately (zero deploy).
- **`connecting_services/refund_agent/` (`M8`):** LangGraph `StateGraph` (`state`, `nodes`, `tools`) querying Postgres `orders` via parameterized SQL, bound to `http://edge-nginx/v1` with its own team API key and `recursion_limit`.
- **`connecting_services/mcp_analytics/` (Bonus):** Read-only `FastMCP` server (`stdio` + Streamable HTTP `:8002` behind `edge_nginx /mcp` with `X-Internal-Admin-Token`). Queries Postgres, OpenSearch, and Redis via 5 read-only tools: `get_top_spending_teams`, `get_team_metrics`, `get_provider_health`, `get_ab_and_shadow_report`, and `get_eval_comparison`. Zero mutations or raw PII/key-hash exposure.

---

## 5. Datastores & Dependency Isolation

- **PostgreSQL (`backend/datastores/postgres/init.sql`):** `teams` (including `shadow_config` and `ab_config`), `api_keys`, `prompts`, `prompt_versions`, `eval_datasets`, `eval_runs`, `orders`. Validated via `validate_schema.py`.
- **OpenSearch (`backend/datastores/opensearch/traces_mapping.json`):** `tomato-traces` index mapping with `is_shadow`, `parent_trace_id`, and `ab_variant` fields.
- **Per-Service Dependencies:**
  - `frontend/package.json`: Next.js, React 19, TypeScript (`strict: true`, `allowJs: false`), shadcn/ui (Tailwind CSS + Lucide), TanStack Query (server state), Zustand (client UI state), Zod.
  - `gateway_services/bff_zod_barrier/package.json`: Hono, `@hono/node-server`, Zod, TypeScript (`strict: true`).
  - `gateway_services/llm_gateway/requirements.txt`: FastAPI, `uvicorn[standard]`, `orjson`, `httpx`, `redis`, `qdrant-client`, `fastembed`, Presidio, `jsonschema`, `jinja2`, `tiktoken` (no `ragas` or `langgraph`).
  - `backend/eval_runner/requirements.txt`: `ragas`, `langchain-openai`, `datasets`.
  - `connecting_services/refund_agent/requirements.txt`: `langgraph`, `langchain-openai`, `asyncpg`.

---

## 6. Security, Guardrails & CI Verification

- **Central Guardrails Registry:** `.agents/guardrails/` (`building_guardrails.md`, `door_guardrails.md`, `open_source_suite.md`).
- **GitHub Actions (`.github/workflows/ci.yml`):** SQL schema check, `docker compose config`, `ruff`, `mypy`, `bandit`, `pytest`, `tsc --noEmit`, `next build`, plus Claude security audit & `gitleaks`.
- **Load Test (`G2`):** `tests/load/` runs 50 concurrent SSE streams against a fast upstream stub to verify pure gateway overhead `p95 < 50 ms`, documented in `README.md`.
- **Walkthrough Readiness (10x Scale Plan):** First bottlenecks at 10x traffic are hot-path ONNX embeddings, CPU-bound NLP, and single-Redis/Postgres write contention; mitigated via L1 Redis exact-hash bypass, horizontal stateless Gateway replicas behind Nginx, Redis pipelining/Lua, and scaled `trace-workers` in the consumer group.

