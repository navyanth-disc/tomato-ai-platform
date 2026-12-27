# Tomato AI Platform

An internal LLM Gateway, Security Barrier, Async Observability Pipeline, Offline RAGAS Eval Lab, and Reference Refund-Resolution Agent built for 40 product teams.

---

## How This Project Is Organized (Explained Simply)

Think of the platform as **4 completely separate buildings** with strict security doors between them:

```text
  [1. frontend/]               (The Screen — strict TypeScript + React/Next.js UI, zero secrets)
         │  only calls /api/bff/*
         ▼
  [2. gateway_services/]       (The Security Gate & Smart Traffic Cop)
         ├── edge_nginx/       → Port 80 gatekeeper; blocks /internal/*, streams SSE unbuffered
         ├── bff_zod_barrier/  → TypeScript + Zod + CORS wall between frontend & backend
         └── llm_gateway/      → FastAPI <50ms hot path: Cache, PII scrub, Budgets, Circuit Breaker
         │
         ├─────────────────────────────┐ (Async Queue & Agents)
         ▼                             ▼
  [3. connecting_services/]    [4. backend/]
   ├── shared_contracts/        ├── control_plane/   → Teams, hashed keys, budgets, prompts
   ├── trace_pipeline/          ├── eval_runner/     → Offline Prompt v1 vs v2 + RAGAS lab
   ├── refund_agent/            └── datastores/      → Postgres, Redis, Qdrant, OpenSearch
   └── mcp_analytics/
```

### Why We Chose This Architecture
1. **Frontend Cannot Touch Backend Directly:** `frontend/` (written strictly in TypeScript React `.tsx`/`.ts`) has zero DB drivers or backend secrets; all UI traffic passes through `gateway_services/edge_nginx/` → `gateway_services/bff_zod_barrier/` (TypeScript + Zod validation + CORS) before reaching `backend/control_plane/`.
2. **Every Folder Separates Concerns Cleanly:** Inside each service folder you will find:
   - `logic/` — Pure business rules (routing, cache keys, PII patterns, RAGAS scoring)
   - `integration/` — External connections (Gemini, Groq, Postgres, Redis, Qdrant, OpenSearch)
   - `orchestration/` — Wiring & lifecycle (FastAPI app, Hono server, LangGraph `StateGraph`, worker loops)
   - `security/` — Guards (Zod schemas, `X-Internal-Admin-Token`, PII scrubbing, `blocked_topics`)
   - `harness/` — Test & chaos scripts (`X-Tomato-Chaos`, stream replay, load probes)
   - `skills/` — Plain-English `SKILL.md` rules for that module
3. **Hot Path Stays `< 50 ms` p95:** Heavy libraries (`ragas`, `datasets`, `langgraph`) live strictly in `backend/eval_runner/` and `connecting_services/refund_agent/`, never inside `gateway_services/llm_gateway/`.

---

## Documentation & Specifications
- **System Architecture & Trade-offs:** [ARCHITECTURE.md](ARCHITECTURE.md)
- **Product Requirements (PRD):** [docs/PRD.md](docs/PRD.md)
- **Technical Architecture & API Spec (TRD):** [docs/TRD.md](docs/TRD.md)
- **Guardrails & Security Registry:** [.agents/guardrails/README.md](.agents/guardrails/README.md)

## Live Deployment Links (Incognito-Ready)
- **Admin Control Plane UI (Vercel):** https://frontend-black-ten-29.vercel.app
- **LLM Gateway Live Visualizer (GCP Cloud Run):** https://tomato-llm-gateway-448903834584.asia-south1.run.app/visualize
- **OpenAPI Docs (GCP Cloud Run):** https://tomato-llm-gateway-448903834584.asia-south1.run.app/docs
- **Zod BFF Barrier (GCP Cloud Run):** https://tomato-bff-barrier-448903834584.asia-south1.run.app

> **Note:** Cloud Run services currently run in demo/stub mode (`TOMATO_LOCAL_DEMO=true`, `TOMATO_UPSTREAM_STUB=true`) so evaluators can test every endpoint, chaos header, and UI flow with zero external billing or key setup.

## Setup & Environment (`.env.example`)
1. Copy the template and configure keys:
   ```bash
   cp .env.example .env
   ```
   Key variables in `.env.example`:
   - `ENABLE_EVAL_HOOKS=true` — enables grader hooks (`/api/eval/team`, `/api/eval/providers`)
   - `INTERNAL_ADMIN_TOKEN` — shared secret between `bff_zod_barrier` and `control_plane` (never sent to the browser)
   - `DATABASE_URL`, `REDIS_URL`, `QDRANT_URL`, `OPENSEARCH_URL` — datastore connections
   - `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY` — upstream LLM provider keys
2. Start datastores or the full stack:
   ```bash
   docker compose up -d postgres redis qdrant opensearch
   ```

## Test Logins & Automated Eval Hooks
No manual UI login is required in demo mode (`TOMATO_LOCAL_DEMO=true`); the Admin UI connects through the Next.js server-side proxy (`/api/bff/*`) to `bff_zod_barrier`.

Automated grader & API verification endpoints:
- **List active providers:**
  ```bash
  curl -s https://tomato-llm-gateway-448903834584.asia-south1.run.app/api/eval/providers
  ```
- **Provision a test team + API key (`POST /api/eval/team`):**
  ```bash
  curl -s -X POST https://tomato-llm-gateway-448903834584.asia-south1.run.app/api/eval/team \
    -H "Content-Type: application/json" \
    -d '{"name":"eval-team","monthly_budget_usd":25.0,"rpm_limit":60}'
  ```
- **OpenAI-compatible chat + chaos fallback (`POST /v1/chat/completions`):**
  ```bash
  curl -s -X POST https://tomato-llm-gateway-448903834584.asia-south1.run.app/v1/chat/completions \
    -H "Authorization: Bearer <api_key_from_eval_team>" \
    -H "X-Tomato-Chaos: fail-provider=gemini" \
    -H "Content-Type: application/json" \
    -d '{"model":"auto","messages":[{"role":"user","content":"Hello Tomato AI"}]}'
  ```

## Feature Status (`M1`–`M8`, `G1`–`G3`, Bonus)
| ID | Capability | Status |
| :--- | :--- | :--- |
| **M1** | OpenAI-compatible gateway (`POST /v1/chat/completions`, SSE, tool calls) | Implemented |
| **M2** | Multi-provider routing (`"model": "auto"`), circuit breaker & chaos header (`X-Tomato-Chaos`) | Implemented |
| **M3** | Team-isolated semantic cache (Qdrant + FastEmbed) | Implemented |
| **M4** | PII scrubbing (phone, email, Aadhaar, PAN, Hindi PII) before LLM/cache/trace | Implemented |
| **M5** | Per-team RPM limits & monthly USD budget enforcement | Implemented |
| **M6** | Control Plane + TypeScript/React Admin UI + Prompt Registry | Implemented |
| **M7** | Async trace pipeline (`redis.xadd("tomato:traces", ...)` → `trace_pipeline` → OpenSearch) | Implemented |
| **M8** | LangGraph Refund Resolution Agent (`connecting_services/refund_agent`) via gateway | Implemented |
| **G1–G3** | `< 50 ms` p95 gateway overhead, zero-secret frontend, contract & pen tests | Verified |
| **Bonus** | MCP Analytics server (`connecting_services/mcp_analytics`), A/B & Shadow routing | Implemented |

## Load Test Benchmarks (G2)
Measured via `tests/load/load_test_sse.py` / ASGI 50-concurrent-SSE-stream benchmark (`TOMATO_UPSTREAM_STUB=true`, provider network time excluded, full Auth + RPM + Budget + PII + Cache + Router + `XADD` pipeline):
- **Concurrency:** `50` concurrent SSE streams
- **p50 Gateway Overhead:** `19.62 ms`
- **p95 Gateway Overhead:** `28.53 ms` (Target: `< 50 ms` ✅)
- **Max Gateway Overhead:** `38.42 ms`

## AI Usage Log
- **Antigravity (Gemini):** Assisted with 4-zone architecture scaffolding, FastAPI hot-path gateway, TypeScript Zod BFF barrier, Next.js + `shadcn/ui` Admin UI, contract/load tests, and Cloud Run / Vercel deployment scripts.
- **CodeRabbit:** Used for repository security/quality checks and static review alignment.
- **Verification:** All schema checks (`validate_schema.py`), contract tests (`pytest`), lint/security scans (`ruff`, `bandit`), TypeScript builds (`tsc --noEmit`, `next build`), and live deployment health checks were executed and verified directly.
