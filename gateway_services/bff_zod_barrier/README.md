# `gateway_services/bff_zod_barrier/` — TypeScript + Zod + CORS Barrier (`:3001`)

- `logic/schemas.ts`: Strict `.strict()` Zod schemas for teams, keys, prompts, and eval triggers.
- `security/barrier.ts`: Origin allowlist CORS enforcement and outbound error sanitization.
- `integration/controlPlaneClient.ts`: Forwards validated calls to `control_plane:8001` with `X-Internal-Admin-Token` (plus `TOMATO_LOCAL_DEMO` fallback).
- `orchestration/server.ts`: Hono HTTP server exposing `/api/bff/*`.

