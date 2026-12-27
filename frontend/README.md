# Zone 1: `frontend/` (The Screen Humans Use)

## Plain-English Purpose
Everything inside `frontend/` is **only what appears on the developer's browser screen**—written strictly in **React + TypeScript (`.tsx` / `.ts`)** with `strict: true` and `allowJs: false` ([tsconfig.json](file:///Users/apple/Documents/TomatoAIplatform_theLLMgateway40teamshipon/frontend/tsconfig.json)), using **shadcn/ui** components, **TanStack Query** (server state from `/api/bff/*`), and **Zustand** (local UI state).

## Why It Is Completely Separate
- **Zero backend code, zero Python, zero database passwords, zero LLM API keys.**
- Even if someone inspects the browser Network tab or JavaScript bundle, `frontend/` **never** knows how to talk directly to `backend/` or Postgres/Redis/OpenSearch.
- It only sends HTTP requests to `/api/bff/*` on the same origin (`gateway_services/edge_nginx` -> `gateway_services/bff_zod_barrier`).

## Folder Layout
- `logic/` — UI components & pages (Teams, API Keys, Budgets, Prompts, Evals, Traces).
- `integration/` — Typed fetch client talking strictly to `/api/bff/*`.
- `orchestration/` — Next.js App Router layouts, navigation & client state flow.
- `security/` — CSP headers, output escaping, and developer session checks.
- `harness/` — UI render tests & end-to-end smoke checks.
- `skills/` — Frontend implementation rules (`SKILL.md`).

