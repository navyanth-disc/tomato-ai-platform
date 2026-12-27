# Phase 0 — Base Architecture Research & Decisions

## 1. Single Public Repo with Strict Frontend/Backend Separation
- **Rule alignment:** Competition expects one public GitHub repository (`README.md` with load-test metrics + single `docker compose` topology).
- **Security isolation inside 1 repo:**
  - `apps/admin-ui/` has its own Node/TypeScript dependency tree (`package.json`) and container.
  - React browser components **never** communicate directly with Python backend services (`control-plane:8001`) or datastores. All UI requests go through Next.js Server Route Handlers (`/api/bff/*`) validated by **Zod** and authenticated with `INTERNAL_ADMIN_TOKEN`.
  - Backend services (`services/*`, `apps/refund-agent`) each maintain isolated `requirements.txt` files so hot-path services never carry heavy offline eval/agent dependencies.

## 2. Role Split: Nginx Edge Proxy vs. FastAPI Gateway
- **Nginx (`infra/nginx/nginx.conf`, `:80`):** Fast C-level network/path conditional gate:
  - Routes `/v1/*` and `/api/eval/*` straight to `gateway:8000` with `proxy_buffering off` and `proxy_cache off` for zero-stall SSE streaming.
  - Explicitly blocks external/agent callers from internal/admin-only paths (`/internal/*` → `403`, `control-plane:8001` unreachable from outside `internal` Docker network).
  - Restricts Admin Portal routes (`/`, `/api/bff/*`) to developer/admin access controls (never reachable via gateway API keys).
- **FastAPI Gateway (`services/gateway`):** Owns intelligent LLM routing (`cheapest`, `fastest`, `best_quality`, `model: "auto"`), L1 Redis + L2 Qdrant semantic cache (avoiding unnecessary LLM calls), PII/topic guardrails, circuit breaker (Closed/Open/Half-Open), and `X-Tomato-Chaos` fallback.

## 3. Verified Upstream Streaming & Provider Quirks
- **SSE Anti-Buffering:** `StreamingResponse` emits `"X-Accel-Buffering": "no"` and `"Cache-Control": "no-cache"`; no `GZipMiddleware` on `/v1/*`.
- **Streaming Token Counts (`M3`):** Inject `stream_options={"include_usage": True}` on upstream OpenAI-compatible streams (Gemini & Groq) so final chunks return exact token usage.
- **Gemini Tool-Call Normalization (`M1`):** Track `delta.tool_calls` across streamed chunks and normalize final `finish_reason` to `"tool_calls"` when tool calls were emitted.
- **Connection Pooling (`G2`):** Single pre-heated `httpx.AsyncClient` in FastAPI `lifespan` with explicit connect/read timeouts.

## 4. Hot-Path `< 50 ms` p95 Budget Strategy
- Pre-heat Presidio `AnalyzerEngine` (lightweight `spacy.blank("en")` + compiled Indian Aadhaar/PAN/Phone/Email/Hindi recognizers) and `FastEmbed` quantized ONNX (`BAAI/bge-small-en-v1.5`) once in `lifespan` with `OMP_NUM_THREADS=1` and `ORJSONResponse` + `uvloop` + `httptools`.
- Hot path ends at `redis.xadd("tomato:traces", ...)` (`< 1 ms`); `trace-worker` indexes to OpenSearch asynchronously, and `eval-worker` runs RAGAS offline.

## 5. Zero-Bill Free-Tier Strategy
- **Providers:** Google AI Studio (`GEMINI_API_KEY`) + Groq (`GROQ_API_KEY`) free tiers (with circuit-breaker fallback on `429`).
- **Hosting:** Reproducible `docker-compose.yml` + Terraform IaC (`infra/terraform/`) targeting a single free-tier VM (e.g., Oracle Always Free ARM or GCP trial VM with strict budget alerts) so OpenSearch/Qdrant/Redis/Postgres run without PaaS 512 MB OOMs or cold-sleep outages.

