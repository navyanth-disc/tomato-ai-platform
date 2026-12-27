# Phase 1 Walkthrough — Foundation & Security Boundaries

## Why This Structure
1. **Single Edge Entrypoint (`infra/nginx/nginx.conf`)**: Exposes `:80` only. `/v1/*` and `/api/eval/*` route straight to `gateway:8000` with `proxy_buffering off` so SSE streams never stall; `/` and `/api/bff/*` route to `admin-ui:3000`.
2. **BFF Security Wall (`apps/admin-ui`)**: React UI never calls `control-plane` or datastores directly. Next.js Route Handlers validate all incoming/outgoing payloads with Zod and attach `INTERNAL_ADMIN_TOKEN` over the private `internal` Docker network.
3. **Datastore Separation (`docker-compose.yml` + `infra/postgres/init.sql`)**:
   - **PostgreSQL**: Strict schema source of truth (`teams`, `api_keys`, `prompts`, `prompt_versions`, `eval_datasets`, `eval_runs`, `orders`).
   - **Redis**: Sliding-window RPM limits, hot team/prompt/breaker cache, and `tomato:traces` Redis Stream.
   - **Qdrant**: Multi-tenant Semantic Cache (`semantic_cache`) + Refund Policy RAG (`refund_policy_docs`).
   - **OpenSearch**: Async trace document store for p50/p95 latency, error rate, and spend analytics.
4. **5-Layer `.agents/` Brain**: Organized into `AGENTS.md`, `STATE.md`, `CHANGELOG.md`, `skills/`, `walkthroughs/`, and `rules/`, keeping only skills directly required by this project.

