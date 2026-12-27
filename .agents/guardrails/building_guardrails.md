# Building Guardrails (Inside Each of the 4 Zones)

## 1. `frontend/` (Pure TypeScript + React UI)
- **Type-Safety Gate:** `strict: true`, `allowJs: false`, `noUncheckedIndexedAccess: true` in `frontend/tsconfig.json`. Zero `.js`/`.jsx` source files.
- **XSS & Browser Safety:** No `dangerouslySetInnerHTML`; enforce Content Security Policy (`CSP`); auto-escape all rendered traces/prompts.
- **Zero-Secret Rule:** No `INTERNAL_ADMIN_TOKEN`, LLM API keys, database URLs, or backend imports anywhere in `frontend/`.
- **Secret Masking:** Display only short key prefixes (e.g. `tmt_live_8f3a...`) after initial key creation; never persist keys in `localStorage`.

## 2. `gateway_services/` (Nginx + Zod BFF + FastAPI LLM Gateway)
- **`edge_nginx/`:**
  - `server_tokens off`, `client_max_body_size 2m`, security headers (`nosniff`, `DENY`, `Referrer-Policy`).
  - Hard `403` on `/internal/*`; `proxy_buffering off` + `proxy_cache off` on `/v1/*`.
- **`bff_zod_barrier/`:**
  - Strict CORS allowlist (only the `frontend/` origin; never `*` with credentials).
  - Inbound `z.object(...).strict()` validation rejecting unexpected fields or negative budgets (`400`).
  - Outbound Zod filtering stripping internal DB fields and raw Python tracebacks.
- **`llm_gateway/` (Hot Path `< 50 ms` p95):**
  - **Auth & Limits (`M1`, `M3`):** SHA-256 key lookup, Redis sliding-window RPM (`429 Retry-After`), pre-call + post-call INR/token budget checks.
  - **PII & Topic Policy (`M5`, Bonus):** Scrub Phone, Email, **Aadhaar** (12-digit + Verhoeff checksum), **PAN**, and **Hindi PII** before provider calls, cache writes, and trace logs; reject `blocked_topics` early.
  - **Semantic Cache Safety (`M4`):** Filter strictly by `team_id` + `model/policy` + `prompt_version` + `schema_hash`; bypass cache when `tools` or `temperature > 0.3` are set.
  - **Output Validation (`M5`):** Validate structured JSON output against caller `json_schema` using `jsonschema` with **at most 1 automatic repair retry**.
  - **Resilience (`M2`):** Bounded `httpx` connect/read timeouts, max retry cap, and 3-state Circuit Breaker (`CLOSED → OPEN → HALF-OPEN`) + `X-Tomato-Chaos`.

## 3. `connecting_services/` (Trace Pipeline + Refund Agent + MCP + Shared Contracts)
- **`shared_contracts/`:** Canonical OpenAI, BFF, and trace schemas shared across TypeScript and Python.
- **`trace_pipeline/` (`M7`):**
  - Defensive second-pass PII check before indexing into OpenSearch.
  - `XACK` only after OpenSearch confirms write success; dead-letter / max-retry cap for poisoned stream entries.
- **`refund_agent/` (`M8`):**
  - LLM base URL pinned strictly to `http://edge-nginx/v1` (zero direct provider keys).
  - Parameterized SQL queries only; deterministic refund eligibility & max-₹ caps enforced in Python tools; LangGraph `recursion_limit` to prevent infinite tool loops.
- **`mcp_analytics/` (Bonus):** Read-only tools only; zero write/delete queries; zero raw PII exposed.

## 4. `backend/` (Control Plane + Eval Runner + Datastores)
- **`control_plane/`:**
  - Constant-time `hmac.compare_digest` check on `X-Internal-Admin-Token` for every route.
  - Store only `SHA-256` hashes of API keys in Postgres.
  - Render `{{variables}}` using Jinja2 `SandboxedEnvironment` (`M6`).
- **`eval_runner/` (`M6` + RAGAS):** Hard cap on max dataset rows and max `₹` spend per eval run to protect free-tier provider quotas.
- **`datastores/`:** Enforce `snake_case`, `id PRIMARY KEY`, and no `DROP TABLE` via `.agents/skills/database-schema-validator/scripts/validate_schema.py`.

