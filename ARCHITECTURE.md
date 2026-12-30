# Tomato AI Platform — System Architecture

## 1. 4-Zone Architecture Diagram

```mermaid
flowchart LR
  U["Browser / Product Teams (40 Teams)"] --> FE["Zone 1: frontend/\nNext.js + TypeScript + shadcn/ui\n(Zero secrets, /api/bff/* proxy)"]
  A["Refund Agent (M8)\nLangGraph"] --> GW

  subgraph Z2["Zone 2: gateway_services/"]
    NGINX["edge_nginx (:80)\nBlocks /internal/* (403)"]
    BFF["bff_zod_barrier\nTypeScript + Zod + CORS"]
    GW["llm_gateway (FastAPI <50ms)\nAuth -> RPM/Budget -> PII -> Cache -> Router -> XADD"]
    FE --> BFF
    NGINX --> GW
  end

  subgraph Z3["Zone 3: connecting_services/"]
    TP["trace_pipeline\nRedis Streams XREADGROUP -> OpenSearch"]
    RA["refund_agent (M8)\nLangGraph + RAG"]
    MCP["mcp_analytics (Bonus)\n5 MCP Tools"]
  end

  subgraph Z4["Zone 4: backend/"]
    CP["control_plane\nTeams, Keys, Prompts, Budgets"]
    ER["eval_runner\nOffline RAGAS Evals"]
    PG[("PostgreSQL\nSource of Truth")]
    RD[("Redis\nRPM, Budgets, CB, Streams")]
    QD[("Qdrant\nTeam-isolated Semantic Cache + RAG")]
    OS[("OpenSearch\nAsync Trace Store")]
  end

  BFF --> CP
  GW --> RD
  GW --> QD
  GW -- "XADD tomato:traces" --> RD
  RD -- "XREADGROUP trace-workers" --> TP
  TP --> OS
  CP --> PG
  ER --> PG
  ER --> GW
  MCP --> OS
  MCP --> PG
```

---

## 2. Data Model

### PostgreSQL (`backend/datastores/postgres/init.sql`)
- **`teams`**: `id`, `name`, `monthly_budget_usd`, `rpm_limit`, `created_at`
- **`api_keys`**: `id`, `team_id` (FK), `key_hash`, `key_prefix`, `is_active`
- **`prompts`**: `id`, `slug`, `team_id` (FK), `active_version_id`
- **`prompt_versions`**: `id`, `prompt_id` (FK), `version`, `template`, `traffic_weight`, `is_shadow`
- **`eval_datasets`** & **`eval_runs`**: offline prompt/model evaluation datasets and RAGAS scorecards
- **`orders`**: mock order/refund state used by the M8 `refund_agent`

### Redis & Redis Streams
- **Hot Counters & Budgets:** Per-team sliding-window RPM keys and atomic USD spend counters
- **Circuit Breakers:** Per-provider state (`CLOSED` / `OPEN` / `HALF_OPEN`) with 30s cooldown
- **Async Trace Queue:** Stream `tomato:traces` consumed by group `trace-workers` (`XADD` on hot path, `XREADGROUP` + `XACK` off hot path)

### Qdrant & OpenSearch
- **Qdrant:** Team-scoped semantic cache (`team_id` payload filter prevents cross-team leakage) + refund policy RAG collection
- **OpenSearch:** `tomato-traces` index storing PII-scrubbed request/response traces, latency, cost, fallback events, and A/B or shadow tags

---

## 3. Architectural Trade-offs

| Decision | Choice | Alternative Considered | Rationale |
| :--- | :--- | :--- | :--- |
| **Async Trace Queue** | Redis Streams (`tomato:traces`) | Apache Kafka / GCP Pub/Sub | Reuses existing Redis container, runs identically in local `docker compose` and GCP Memorystore, and avoids Zookeeper/KRaft operational overhead. |
| **Frontend-Backend Isolation** | Next.js BFF proxy + `bff_zod_barrier` + `edge_nginx` | Direct browser-to-FastAPI calls | Enforces strict Zod schema validation at the boundary, strips internal tokens, and blocks `/internal/*` from external `/v1/*` callers with `403`. |
| **Hot-Path Latency (`<50ms` p95)** | `spacy.blank` + regex PII scrubber + FastEmbed | Heavy transformer NER / full Presidio on hot path | Keeps gateway overhead at `19.62 ms` p50 and `28.53 ms` p95 across 50 concurrent SSE streams while scrubbing phone, email, Aadhaar, PAN, and Hindi PII. |
| **Multi-Tenant Semantic Cache** | Qdrant with mandatory `team_id` filter after PII scrub | Global shared cache | Prevents Team A from reading Team B cached answers and guarantees PII is never persisted into vector storage. |
| **10x Scale Evolution** | Stateless Cloud Run / FastAPI replicas + partitioned Redis Streams + managed OpenSearch | Single-node monolith | Gateway workers scale horizontally with zero shared memory; heavy RAGAS evals and trace indexing remain isolated off the hot path. |

