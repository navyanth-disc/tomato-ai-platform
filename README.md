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
- **Product Requirements (PRD):** [docs/PRD.md](docs/PRD.md)
- **Technical Architecture & API Spec (TRD):** [docs/TRD.md](docs/TRD.md)
- **Guardrails & Security Registry:** [.agents/guardrails/README.md](.agents/guardrails/README.md)

## Quick Start (Datastores)

```bash
cp .env.example .env
docker compose up -d postgres redis qdrant opensearch
```

## Load Test Benchmarks (G2)
Measured via `tests/load/load_test_sse.py` / ASGI 50-concurrent-SSE-stream benchmark (`TOMATO_UPSTREAM_STUB=true`, provider network time excluded, full Auth + RPM + Budget + PII + Cache + Router + `XADD` pipeline):
- **Concurrency:** `50` concurrent SSE streams
- **p50 Gateway Overhead:** `19.62 ms`
- **p95 Gateway Overhead:** `28.53 ms` (Target: `< 50 ms` ✅)
- **Max Gateway Overhead:** `38.42 ms`
