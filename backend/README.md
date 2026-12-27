# Zone 4: `backend/` (The Vault, Rules & Offline Science Lab)

## Plain-English Purpose
`backend/` is the private inner room—no browser or external product agent can ever reach it directly.

1. **`control_plane/` (The Rulebook Manager):**
   - Manages teams, SHA-256 hashed API keys, ₹/token budgets, routing policies, and prompt versions.
   - Syncs hot rules to **Redis** so `gateway_services/llm_gateway/` reads them in `< 1 ms`.
   - Only accepts requests bearing `X-Internal-Admin-Token` from `gateway_services/bff_zod_barrier/`.

2. **`eval_runner/` (M6 Offline Prompt & Model Lab — RAGAS):**
   - Runs background comparison tests: `(Prompt v1 vs v2) × (Model A vs Model B)` against eval datasets.
   - Computes **Accuracy (RAGAS)**, **Latency**, and **₹ Cost**, then lets developers promote a winning prompt version with **zero code deploy**.
   - Heavy libraries (`ragas`, `datasets`) live *only* here so the live gateway stays ultra-fast.

3. **`datastores/` (The 4 Storage Engines):**
   - `postgres/init.sql` — Relational source of truth (`teams`, `api_keys`, `prompts`, `eval_*`, `orders`).
   - `redis` — RPM limits, hot config/breaker state, L1 exact cache, Redis Streams (`tomato:traces`).
   - `qdrant` — Multi-tenant L2 semantic cache vectors (`team_id` isolated).
   - `opensearch` — Async trace document store for p50/p95 latency, error rate, and spend dashboards.

