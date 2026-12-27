# `backend/control_plane/` — Internal Control Plane (`:8001`)

- `security/auth.py`: Constant-time `X-Internal-Admin-Token` check, SHA-256 key generation, Jinja2 `SandboxedEnvironment`.
- `logic/models.py`: Pydantic v2 contracts for teams, shadow/A-B configs, keys, prompts, and eval runs.
- `integration/postgres_repo.py`: Parameterized `asyncpg` CRUD + immediate Redis hot-config sync.
- `integration/opensearch_reader.py`: OpenSearch aggregations for `p50`/`p95`, spend by team, G3 shadow & Bonus A/B reports.
- `orchestration/main.py`: Internal FastAPI endpoints (`/internal/*`, unreachable from `frontend_dmz`).

