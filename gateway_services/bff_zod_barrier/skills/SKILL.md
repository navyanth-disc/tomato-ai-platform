---
name: bff-zod-barrier
description: Enforces CORS, session auth, and strict Zod request/response validation between frontend and backend.
---
# BFF Zod Barrier Rules
1. Define Zod schemas in `logic/` (matching `connecting_services/shared_contracts/`).
2. Put backend HTTP forwarders in `integration/`, Hono route wiring in `orchestration/`, CORS + `X-Internal-Admin-Token` injection + error stripping in `security/`, and schema tests in `harness/`.
3. Reject malformed inputs immediately (`400`) and strip raw Python stack traces or unapproved fields before returning to `frontend/`.

