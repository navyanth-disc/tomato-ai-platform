"""
[ZONE: backend | LAYER: orchestration] backend/control_plane/orchestration/main.py
Role: FastAPI orchestration for internal-only Control Plane (:8001).
Pre-Flow (Upstream): gateway_services/bff_zod_barrier/integration/controlPlaneClient.ts (with X-Internal-Admin-Token).
Functional Flow (This File): Enforces require_admin (auth.py), routes /internal/teams, /internal/keys, /internal/prompts, /internal/evals, and /internal/analytics.
Post-Flow (Downstream): postgres_repo.py (Postgres + Redis sync), opensearch_reader.py, and eval_runner queue.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

import asyncpg
import redis.asyncio as aioredis
from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.responses import ORJSONResponse
from opensearchpy import AsyncOpenSearch

from backend.control_plane.integration.opensearch_reader import TraceAnalyticsReader
from backend.control_plane.integration.postgres_repo import ControlPlaneRepository
from backend.control_plane.logic.models import (
    ApiKeyCreate,
    EvalRunCreate,
    PromptVersionCreate,
    TeamCreate,
    TeamUpdate,
)
from backend.control_plane.security.auth import generate_api_key, verify_internal_token

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://tomato:tomato_dev_password@postgres:5432/tomato_ai"
).replace("postgresql+asyncpg://", "postgresql://")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://opensearch:9200")
INTERNAL_ADMIN_TOKEN = os.getenv("INTERNAL_ADMIN_TOKEN", "change-me-to-a-long-random-secret")

_state: Dict[str, Any] = {}


def require_admin(
    x_internal_admin_token: Optional[str] = Header(default=None, alias="X-Internal-Admin-Token"),
) -> None:
    verify_internal_token(INTERNAL_ADMIN_TOKEN, x_internal_admin_token)


@asynccontextmanager
async def lifespan(app: FastAPI):
    pg_pool = await asyncpg.create_pool(DATABASE_URL, min_size=2, max_size=15)
    redis_client = aioredis.from_url(REDIS_URL, decode_responses=True)
    os_client = AsyncOpenSearch(hosts=[OPENSEARCH_URL], verify_certs=False)

    repo = ControlPlaneRepository(pg_pool, redis_client)
    await repo.warm_all_caches()

    _state["pg"] = pg_pool
    _state["redis"] = redis_client
    _state["os"] = os_client
    _state["repo"] = repo
    _state["analytics"] = TraceAnalyticsReader(os_client)
    yield
    await os_client.close()
    await redis_client.aclose()
    await pg_pool.close()


app = FastAPI(
    title="Tomato Control Plane (Internal Only)",
    lifespan=lifespan,
    default_response_class=ORJSONResponse,
)


def get_repo() -> ControlPlaneRepository:
    return _state["repo"]


def get_analytics() -> TraceAnalyticsReader:
    return _state["analytics"]


@app.get("/healthz")
async def healthz() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/internal/teams", dependencies=[Depends(require_admin)])
async def list_teams(repo: ControlPlaneRepository = Depends(get_repo)) -> Dict[str, Any]:
    return {"teams": await repo.list_teams()}


@app.post("/internal/teams", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
async def create_team(payload: TeamCreate, repo: ControlPlaneRepository = Depends(get_repo)) -> Dict[str, Any]:
    raw_key, key_prefix, key_hash = generate_api_key()
    team = await repo.create_team_with_key(
        name=payload.name,
        routing_policy=payload.routing_policy,
        budget_inr=payload.budget_inr,
        token_limit=payload.token_limit,
        rpm_limit=payload.rpm_limit,
        blocked_topics=payload.blocked_topics,
        shadow_config=payload.shadow_config.model_dump(),
        ab_config=payload.ab_config.model_dump(),
        threshold=payload.cache_similarity_threshold,
        ttl=payload.cache_ttl_seconds,
        key_prefix=key_prefix,
        key_hash=key_hash,
    )
    return {"team": team, "api_key": raw_key}


@app.patch("/internal/teams/{team_id}", dependencies=[Depends(require_admin)])
async def patch_team(
    team_id: str, payload: TeamUpdate, repo: ControlPlaneRepository = Depends(get_repo)
) -> Dict[str, Any]:
    updates = payload.model_dump(exclude_none=True)
    if "shadow_config" in updates and payload.shadow_config is not None:
        updates["shadow_config"] = payload.shadow_config.model_dump()
    if "ab_config" in updates and payload.ab_config is not None:
        updates["ab_config"] = payload.ab_config.model_dump()
    updated = await repo.update_team(team_id, updates)
    if not updated:
        raise HTTPException(status_code=404, detail="Team not found")
    return {"team": updated}


@app.get("/internal/keys", dependencies=[Depends(require_admin)])
async def list_keys(
    team_id: Optional[str] = None, repo: ControlPlaneRepository = Depends(get_repo)
) -> Dict[str, Any]:
    return {"keys": await repo.list_keys(team_id)}


@app.post("/internal/keys", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
async def create_key(payload: ApiKeyCreate, repo: ControlPlaneRepository = Depends(get_repo)) -> Dict[str, Any]:
    raw_key, key_prefix, key_hash = generate_api_key()
    row = await repo.create_api_key(
        team_id=payload.team_id,
        label=payload.label,
        key_prefix=key_prefix,
        key_hash=key_hash,
        rpm_limit=payload.rpm_limit,
    )
    return {"key": row, "api_key": raw_key}


@app.delete("/internal/keys/{key_id}", dependencies=[Depends(require_admin)])
async def revoke_key(key_id: str, repo: ControlPlaneRepository = Depends(get_repo)) -> Dict[str, Any]:
    ok = await repo.revoke_key(key_id)
    if not ok:
        raise HTTPException(status_code=404, detail="API key not found")
    return {"revoked": True}


@app.get("/internal/prompts", dependencies=[Depends(require_admin)])
async def list_prompts(repo: ControlPlaneRepository = Depends(get_repo)) -> Dict[str, Any]:
    return {"prompts": await repo.list_prompts()}


@app.post("/internal/prompts", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
async def create_prompt_version(
    payload: PromptVersionCreate, repo: ControlPlaneRepository = Depends(get_repo)
) -> Dict[str, Any]:
    row = await repo.create_prompt_version(
        name=payload.name,
        description=payload.description,
        system_template=payload.system_template,
        user_template=payload.user_template,
        variables=payload.variables,
        promote=payload.promote,
    )
    return {"prompt_version": row}


@app.post("/internal/prompts/{prompt_name}/promote/{version}", dependencies=[Depends(require_admin)])
async def promote_prompt(
    prompt_name: str, version: int, repo: ControlPlaneRepository = Depends(get_repo)
) -> Dict[str, Any]:
    ok = await repo.promote_prompt_version(prompt_name, version)
    if not ok:
        raise HTTPException(status_code=404, detail="Prompt or version not found")
    return {"promoted": True, "prompt_name": prompt_name, "active_version": version}


@app.get("/internal/evals", dependencies=[Depends(require_admin)])
async def list_evals(repo: ControlPlaneRepository = Depends(get_repo)) -> Dict[str, Any]:
    return {"eval_runs": await repo.list_eval_runs()}


@app.post("/internal/evals", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
async def trigger_eval(payload: EvalRunCreate, repo: ControlPlaneRepository = Depends(get_repo)) -> Dict[str, Any]:
    run = await repo.create_eval_run(
        dataset_name=payload.dataset_name,
        prompt_name=payload.prompt_name,
        versions=payload.versions,
        models=payload.models,
        items=payload.items,
    )
    return {"eval_run": run}


@app.get("/internal/metrics/overview", dependencies=[Depends(require_admin)])
async def metrics_overview(analytics: TraceAnalyticsReader = Depends(get_analytics)) -> Dict[str, Any]:
    return await analytics.get_overview()


@app.get("/internal/metrics/experiments", dependencies=[Depends(require_admin)])
async def metrics_experiments(analytics: TraceAnalyticsReader = Depends(get_analytics)) -> Dict[str, Any]:
    return await analytics.get_ab_and_shadow_report()


@app.get("/internal/traces", dependencies=[Depends(require_admin)])
async def recent_traces(
    limit: int = 50, analytics: TraceAnalyticsReader = Depends(get_analytics)
) -> Dict[str, Any]:
    bounded = max(1, min(limit, 200))
    return {"traces": await analytics.list_recent_traces(bounded)}


@app.get("/internal/orders", dependencies=[Depends(require_admin)])
async def list_orders(repo: ControlPlaneRepository = Depends(get_repo)) -> Dict[str, Any]:
    return {"orders": await repo.list_orders()}

