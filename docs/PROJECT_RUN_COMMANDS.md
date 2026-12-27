# Tomato AI Platform — Manual Run & Port Inspection Guide

Use this guide to open, inspect, and test **every port, database, portal, and pipeline** manually.

---

## 1. Quick Boot Commands

### Option A — Full Stack in Docker (Postgres + Redis + Qdrant + OpenSearch + All Services)
```bash
cp .env.example .env
# Add real GEMINI_API_KEY and GROQ_API_KEY in .env
docker compose --profile app up --build -d
```

### Option B — Local Standalone Demo (No Docker Required)
```bash
# Terminal 1: LLM Gateway + Backend Visualizer (:8000)
TOMATO_LOCAL_DEMO=true TOMATO_UPSTREAM_STUB=true ENABLE_EVAL_HOOKS=true \
  PYTHONPATH=. .venv/bin/uvicorn gateway_services.llm_gateway.orchestration.app:app --host 127.0.0.1 --port 8000

# Terminal 2: Zod BFF Security Barrier (:3001)
cd gateway_services/bff_zod_barrier
TOMATO_LOCAL_DEMO=true GATEWAY_DEMO_URL=http://127.0.0.1:8000 PORT=3001 npm start

# Terminal 3: TypeScript React Frontend UI (:3000)
cd frontend
BFF_INTERNAL_URL=http://127.0.0.1:3001 PORT=3000 npm start
```

---

## 2. Every Port & Portal Checklist

| Port | Service / Portal | URL / Command to Open & Verify |
| :--- | :--- | :--- |
| **`:80`** | **Nginx Edge Gate (`edge_nginx`)** | `http://localhost` (Admin UI) · `http://localhost/healthz` · `http://localhost/internal/teams` (must return **`403`**) |
| **`:3000`** | **Frontend Admin UI (`frontend`)** | Open `http://localhost:3000` (Observability, Teams & Budgets, Prompts & RAGAS, Live Traces, M8 Orders) |
| **`:3001`** | **Zod + CORS BFF (`bff_zod_barrier`)** | `curl http://localhost:3001/api/bff/healthz` · `curl http://localhost:3001/api/bff/teams` |
| **`:8000`** | **LLM Gateway + Visualizer (`llm_gateway`)** | Open `http://localhost:8000/visualize` (Live Backend Monitor) · `http://localhost:8000/docs` (Swagger API Portal) |
| **`:8001`** | **Control Plane (`control_plane`)** | Internal-only in Docker: `docker compose exec control-plane curl -s http://localhost:8001/healthz` |
| **`:8002`** | **Bonus MCP Server (`mcp_analytics`)** | `http://localhost/mcp` (via Nginx) or `PYTHONPATH=. .venv/bin/python -m connecting_services.mcp_analytics.orchestration.server --stdio` |
| **`:5432`** | **PostgreSQL (`postgres`)** | `docker compose exec postgres psql -U tomato -d tomato_ai` |
| **`:6379`** | **Redis + Streams (`redis`)** | `docker compose exec redis redis-cli` |
| **`:6333`** | **Qdrant Vector Dashboard (`qdrant`)** | Open **`http://localhost:6333/dashboard`** in Chrome |
| **`:9200`** | **OpenSearch Trace Store (`opensearch`)** | Open `http://localhost:9200/_cluster/health?pretty` · `http://localhost:9200/tomato-traces/_search?pretty` |

---

## 3. Manual Database & Pipeline Checks

### PostgreSQL (`:5432`)
```sql
\dt
SELECT name, routing_policy, budget_inr, spent_inr FROM teams;
SELECT order_code, customer_tier, amount_inr, delivery_delay_mins, refund_status FROM orders;
SELECT p.name, p.active_version, pv.version, pv.is_promoted FROM prompts p JOIN prompt_versions pv ON pv.prompt_id = p.id;
```

### Redis & Trace Pipeline (`:6379`)
```bash
# Inside redis-cli:
XLEN tomato:traces
XREVRANGE tomato:traces + - COUNT 5
XPENDING tomato:traces trace-workers
GET tomato:metrics:cache_hits
```
Check Trace Worker logs:
```bash
docker compose --profile app logs -f trace-pipeline
```

### M8 Refund Agent & M6 Eval Runner
```bash
# Run M8 Refund Agent end-to-end through Gateway:
docker compose --profile app run --rm refund-agent

# Run Unit, Contract, Chaos & Pen-Tests:
PYTHONPATH=. .venv/bin/pytest -v tests/contract/test_gateway_and_pentest.py

# Run 50-Concurrent-SSE-Stream Load Test (G2):
PYTHONPATH=. .venv/bin/python tests/load/load_test_sse.py
```

---

## 4. Should You Use Postman for Manual API Testing?
**Yes—Postman (or Hoppscotch) is great for saving a 1-click demo collection** alongside your automated `pytest` suite:
1. `GET http://localhost:8000/api/eval/providers`
2. `POST http://localhost:8000/api/eval/team` (save returned `api_key` into a Postman environment variable `{{TOMATO_KEY}}`)
3. `POST http://localhost:8000/v1/chat/completions` with `Authorization: Bearer {{TOMATO_KEY}}`
4. Duplicate #3 with header `X-Tomato-Chaos: fail-provider=gemini` to demo live fallback in 1 click.

*Tip for `stream: true` (SSE):* Postman buffers some SSE previews depending on version; use `curl -N` in terminal when demoing token-by-token live streaming:
```bash
curl -N -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $TOMATO_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","stream":true,"messages":[{"role":"user","content":"My phone is 9876543210, explain refunds"}]}'
```

