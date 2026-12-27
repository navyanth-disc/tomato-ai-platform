# Project Changelog

Changes are appended with timestamp format: `dd/mm/yyyy HH:MM`.

---

**24/12/2026 21:40**
- Initialized project brain (`.agents/AGENTS.md`, `STATE.md`, `CHANGELOG.md`).
- Scaffolded Step 1 foundation: `docker-compose.yml`, `infra/nginx/nginx.conf`, `infra/postgres/init.sql`, `.env.example`, `.gitignore`, and `.github/workflows/ci.yml`.


**24/12/2026 21:44**
- Cleaned unnecessary skills (`license-header-adder`, `always-verify-gcp`) and empty `resources/` folder.
- Reorganized `.agents/` into standard 5-layer brain (`skills/`, `walkthroughs/phase1_foundation.md`, `rules/`) and updated `validate_schema.py` paths in `AGENTS.md` and `.github/workflows/ci.yml`.
- Scaffolded clean monorepo directory tree (`apps/`, `services/`, `packages/`, `infra/`, `tests/`, `README.md`).

**24/12/2026 22:10**
- Locked Phase 0 Architecture Research ADR (`.agents/walkthroughs/phase0_architecture_research.md`) and added MIT `LICENSE`.
- Updated `infra/nginx/nginx.conf` to explicitly block `/internal/*` (`403`) and isolate developer portal vs `/v1/*` gateway streaming.
- Created isolated dependency manifests (`services/*/requirements.txt`, `apps/refund-agent/requirements.txt`, `requirements-dev.txt`, `apps/admin-ui/package.json`).

**24/12/2026 22:20**
- Restructured entire repository into 4 crystal-clear zones: `frontend/`, `gateway_services/` (`edge_nginx`, `bff_zod_barrier`, `llm_gateway`), `connecting_services/` (`shared_contracts`, `trace_pipeline`, `refund_agent`, `mcp_analytics`), and `backend/` (`control_plane`, `eval_runner`, `datastores`).
- Added separated `logic/`, `integration/`, `orchestration/`, `security/`, `harness/`, and `skills/` inside every module, plus plain-English `README.md` guides per zone.
- Updated `docker-compose.yml` (with isolated `frontend_dmz`, `edge`, and `internal` networks), `nginx.conf`, `.github/workflows/ci.yml`, and `.agents/` brain docs.

**24/12/2026 22:32**
- Added strict TypeScript configurations (`strict: true`, `allowJs: false`, `noUncheckedIndexedAccess: true`) for React UI (`frontend/tsconfig.json`) and Zod BFF (`gateway_services/bff_zod_barrier/tsconfig.json`), and updated `frontend/skills/SKILL.md` + CI guards.

**25/12/2026 00:26**
- Created `.agents/guardrails/` (`README.md`, `building_guardrails.md`, `door_guardrails.md`, `open_source_suite.md`) as the central agent guardrails brain and referenced it in `.agents/AGENTS.md` and `.agents/STATE.md`.

**25/12/2026 00:36**
- Created `docs/PRD.md` and `docs/TRD.md` capturing the full 4-zone architecture, M1–M8 + G1–G3 + Bonus requirements, API contracts, hot-path `<50ms` pipeline, and free-tier/open-source guardrails.
- Linked PRD, TRD, and `.agents/guardrails/` in `README.md` and `.agents/STATE.md`.

**25/12/2026 00:52**
- Added Shadow Traffic (`G3`: `teams.shadow_config`, `is_shadow`, `parent_trace_id`) and A/B Routing (`Bonus`: `teams.ab_config`, `ab_variant`) to `backend/datastores/postgres/init.sql`, `backend/datastores/opensearch/traces_mapping.json`, `docs/TRD.md`, and `gateway_services/llm_gateway/skills/SKILL.md`.

**27/12/2026 12:15**
- Fully integrated Bonus MCP Analytics architecture (`connecting_services/mcp_analytics/`: `README.md`, `SKILL.md`, `redis` dependency, `:8002` Streamable HTTP + `stdio`, Nginx `/mcp` route, `TRD.md` 5-tool spec, and `Door 6` read-only guardrail).

**27/12/2026 13:00**
- Locked frontend component & state stack: **shadcn/ui** + Tailwind CSS, **TanStack Query** (server state via `/api/bff/*`), and **Zustand** (client UI state) in `frontend/package.json`, `frontend/skills/SKILL.md`, `frontend/README.md`, and `docs/TRD.md`.

**27/12/2026 17:30**
- Built full 4-zone implementation: `backend/` (`control_plane`, `eval_runner`), `gateway_services/` (`llm_gateway` + `/visualize`, `bff_zod_barrier`), `connecting_services/` (`trace_pipeline`, `refund_agent`, `mcp_analytics`), and `frontend/` (TypeScript React + shadcn/ui + TanStack Query + Zustand + `vercel.json`).
- Verified SQL schema (`validate_schema.py`), `pytest` (8/8), `ruff`, `bandit` (0 medium/high issues), `bff_zod_barrier` & `frontend` builds, `docker-compose config`, and G2 50-stream load test (`p50=19.62ms`, `p95=28.53ms`).
- Added `docs/WALKTHROUGH_FRAME_BY_FRAME.md` and started live local servers on `:8000`, `:3001`, and `:3000`.

**27/12/2026 23:20**
- Created `docs/PROJECT_RUN_COMMANDS.md` (all ports, Postgres/Redis/Qdrant/OpenSearch manual checks, Postman vs `curl -N` guide) and `docs/FUTURE_ROADMAP.md` (System-1 calibrated precision wrapper + adversarial simulation sandbox).
- Added per-service spontaneous memory `README.md` files across `llm_gateway/`, `bff_zod_barrier/`, `control_plane/`, `eval_runner/`, `trace_pipeline/`, and `refund_agent/`.
