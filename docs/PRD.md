# Product Requirements Document (PRD) — Tomato AI Platform

**Version:** 1.0  
**License:** MIT Open Source  
**Target Users:** 40 internal Tomato product teams, platform developers/admins, and automated evaluation suites.

---

## 1. Problem Statement & Goals

### Problem
Tomato has 40 product teams calling 5 LLM providers directly from individual codebases:
- **Unpredictable Spend:** No per-team token or `₹` budget visibility or hard caps.
- **Single-Provider Outages:** A single provider outage previously took customer support down for 3 hours.
- **Prompt Chaos:** No central versioning or zero-deploy rollback/promotion; no offline quality comparison.
- **PII Leakage:** Customer phone numbers, emails, Aadhaar, and PAN numbers leak into third-party provider requests and logs.

### Product Goals
1. Provide **one OpenAI-compatible AI Gateway** (`POST /v1/chat/completions`) for all 40 teams with `< 50 ms` p95 gateway overhead.
2. Eliminate single-provider downtime via **policy routing, automatic retries, fallback, and a 3-state circuit breaker**.
3. Enforce **per-key RPM limits, per-team token & `₹` budgets, PII redaction, topic bans, and JSON-schema repair**.
4. Cut redundant LLM spend via a **team-isolated semantic cache**.
5. Deliver **non-blocking observability**, **versioned prompt registry + offline RAGAS evals**, an **Admin UI**, and a **live M8 Refund-Resolution Agent**.

---

## 2. User Personas & Access Boundaries

| Persona | Access Zone | What They Can Do |
| :--- | :--- | :--- |
| **Product Team Services / M8 Agent** | `gateway_services/edge_nginx` (`/v1/*`) | Call `/v1/chat/completions` with a team `Bearer` API key. Blocked from admin portals (`/internal/*` → `403`). |
| **Platform Developers / Admins** | `frontend/` → `bff_zod_barrier/` → `backend/control_plane/` | Manage teams, API keys, budgets, routing policies, prompts, evals, and view traces/dashboards. |
| **Automated Competition Grader** | `gateway_services/edge_nginx` (`/api/eval/*`, `/v1/*`) | Provision test teams (`POST /api/eval/team`), discover chaos providers (`GET /api/eval/providers`), and inject `X-Tomato-Chaos`. |

---

## 3. Functional Requirements Scope

### Mandatory Requirements (`M1`–`M8`)
- **M1 — OpenAI-Compatible Gateway:**
  - `POST /v1/chat/completions` with `Authorization: Bearer <key>`, `stream: true` (SSE), and `tools` / `tool_calls` across `>= 2` real LLM providers (Gemini + Groq).
  - Per-team API keys (hashed at rest). Unknown model names or `"model": "auto"` route via team policy.
- **M2 — Routing & Resilience:**
  - Per-route/team policies: `cheapest`, `fastest`, `best_quality`.
  - Automatic fallback on `429`, `5xx`, and timeouts with exponential backoff + jitter and a 3-state circuit breaker (`CLOSED → OPEN → HALF-OPEN`).
  - Header `X-Tomato-Chaos: fail-provider=<name>` forces that provider to fail for that request; gateway must fall back and still return `200 OK`.
- **M3 — Budgets & Rate Limits:**
  - Per-team token and `₹` budgets; per-key RPM limits returning clear HTTP `429` errors.
  - Usage accounting matching provider-reported token counts (including streaming `include_usage`).
- **M4 — Multi-Tenant Semantic Cache:**
  - Embedding-based cache with configurable similarity threshold and TTL, strictly isolated per `team_id`, exposing hit-rate metrics, with safeguards so wrong answers are never served.
- **M5 — Guardrails:**
  - Redact phone, email, Aadhaar, and PAN patterns *before* sending to providers and *before* storing in cache or trace logs.
  - Per-team `blocked_topics` enforcement.
  - JSON-schema validation on structured outputs with **one** automatic repair retry.
- **M6 — Prompt Registry & Evals:**
  - Versioned prompts with `{{variables}}`; zero-deploy promotion of active version.
  - Eval datasets & background comparison runs (`prompt v1` vs `v2` across `>= 2` models) scoring accuracy (RAGAS + deterministic checks), latency, and `₹` cost.
- **M7 — Async Observability:**
  - Non-blocking per-request trace (`route`, `provider`, `tokens`, `₹`, `latency`, `cache_hit`, `fallback`) queued off the hot path to the trace store.
  - Dashboard displaying p50/p95 latency, error rate, cache hit rate, and spend by team.
- **M8 — Reference Agent:**
  - Tomato refund-resolution agent with tools against a mock `orders` Postgres database, routing 100% of LLM calls through the gateway with visible traces.

### Good-to-Have (`G1`–`G3`) & Bonus
- **G1:** TypeScript + React Admin UI (`frontend/`) behind Zod BFF (`bff_zod_barrier/`).
- **G2:** Load test of **50 concurrent SSE streams** proving pure gateway overhead `p95 < 50 ms` (documented in `README.md`).
- **G3:** Async shadow traffic to a candidate model with a comparison report.
- **Bonus:**
  - Platform Analytics MCP server (*"which team spent the most yesterday?"*).
  - Online A/B routing with live variant metrics.
  - Hindi Devanagari PII detection.

---

## 4. Non-Functional Requirements & Acceptance Criteria

| Metric | Target |
| :--- | :--- |
| Gateway overhead (`p95`, excluding upstream LLM time) | `< 50 ms` at 50 concurrent streams |
| Availability under single-provider failure / `X-Tomato-Chaos` | `100%` successful failover response |
| PII leakage in provider payloads, cache, or OpenSearch traces | `0` unredacted Phone / Email / Aadhaar / PAN / Hindi PII |
| Frontend direct exposure to `backend/` or secrets | `0` direct routes (`frontend_dmz` isolated) |
| Hosting & LLM provider cost risk | ₹0 free-tier / open-source only (zero surprise bills) |

