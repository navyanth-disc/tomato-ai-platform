---
name: control-plane-backend
description: Rules for internal-only Teams, Hashed Keys, Budgets, Policies, and Prompt Registry (M3, M6).
---
# Control Plane Rules
1. `logic/`: SHA-256 key hashing (never store raw keys), team/budget CRUD, zero-deploy prompt promotion.
2. `integration/`: `asyncpg`/SQLAlchemy Postgres repository, OpenSearch dashboard aggregation queries, Redis hot-config sync.
3. `orchestration/`: Internal FastAPI app (`:8001`, unreachable from outside `internal` network).
4. `security/`: Require `X-Internal-Admin-Token` on all routes; validate SQL via `.agents/skills/database-schema-validator/scripts/validate_schema.py`.
5. `harness/`: Team/key lifecycle & prompt promotion tests.

