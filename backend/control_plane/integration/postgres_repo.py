"""
[ZONE: backend | LAYER: integration] backend/control_plane/integration/postgres_repo.py
Role: PostgreSQL asyncpg repository and Redis hot-config sync for Control Plane.
Pre-Flow (Upstream): Validated team, API key, prompt, and eval payloads from control_plane/orchestration/main.py.
Functional Flow (This File): Executes parameterized Postgres CRUD and immediately syncs team config/key hashes into Redis for <50ms gateway lookups.
Post-Flow (Downstream): PostgreSQL source-of-truth tables and Redis hot keys read by llm_gateway.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import asyncpg
import redis.asyncio as aioredis


class ControlPlaneRepository:
    """Handles Postgres CRUD and immediate Redis hot-config synchronization."""

    def __init__(self, pg_pool: asyncpg.Pool, redis_client: aioredis.Redis) -> None:
        self._pg = pg_pool
        self._redis = redis_client

    async def sync_team_to_redis(self, team_id: str) -> None:
        row = await self._pg.fetchrow(
            """
            SELECT id::text, name, routing_policy, budget_inr::float, spent_inr::float,
                   token_limit, tokens_used, blocked_topics, shadow_config, ab_config,
                   cache_similarity_threshold::float, cache_ttl_seconds
            FROM teams WHERE id = $1::uuid
            """,
            team_id,
        )
        if not row:
            return
        payload = {
            "team_id": row["id"],
            "name": row["name"],
            "routing_policy": row["routing_policy"],
            "budget_inr": float(row["budget_inr"]),
            "spent_inr": float(row["spent_inr"]),
            "token_limit": int(row["token_limit"]),
            "tokens_used": int(row["tokens_used"]),
            "blocked_topics": json.loads(row["blocked_topics"])
            if isinstance(row["blocked_topics"], str)
            else row["blocked_topics"],
            "shadow_config": json.loads(row["shadow_config"])
            if isinstance(row["shadow_config"], str)
            else row["shadow_config"],
            "ab_config": json.loads(row["ab_config"])
            if isinstance(row["ab_config"], str)
            else row["ab_config"],
            "cache_similarity_threshold": float(row["cache_similarity_threshold"]),
            "cache_ttl_seconds": int(row["cache_ttl_seconds"]),
        }
        await self._redis.set(f"tomato:team:{team_id}", json.dumps(payload))

    async def sync_key_to_redis(
        self, key_hash: str, team_id: str, rpm_limit: int, is_active: bool
    ) -> None:
        if not is_active:
            await self._redis.delete(f"tomato:key:{key_hash}")
            return
        await self._redis.set(
            f"tomato:key:{key_hash}",
            json.dumps({"team_id": team_id, "rpm_limit": rpm_limit, "is_active": True}),
        )

    async def sync_prompt_to_redis(self, prompt_name: str) -> None:
        row = await self._pg.fetchrow(
            """
            SELECT p.name, pv.version, pv.system_template, pv.user_template, pv.variables_json
            FROM prompts p
            JOIN prompt_versions pv ON pv.prompt_id = p.id AND pv.version = p.active_version
            WHERE p.name = $1
            """,
            prompt_name,
        )
        if not row:
            return
        await self._redis.set(
            f"tomato:prompt:{prompt_name}:active",
            json.dumps(
                {
                    "name": row["name"],
                    "version": int(row["version"]),
                    "system_template": row["system_template"],
                    "user_template": row["user_template"],
                    "variables": json.loads(row["variables_json"])
                    if isinstance(row["variables_json"], str)
                    else row["variables_json"],
                }
            ),
        )

    async def warm_all_caches(self) -> None:
        team_rows = await self._pg.fetch("SELECT id::text FROM teams")
        for row in team_rows:
            await self.sync_team_to_redis(row["id"])
        key_rows = await self._pg.fetch(
            "SELECT key_hash, team_id::text, rpm_limit, is_active FROM api_keys WHERE is_active = TRUE"
        )
        for row in key_rows:
            await self.sync_key_to_redis(
                row["key_hash"], row["team_id"], int(row["rpm_limit"]), bool(row["is_active"])
            )
        prompt_rows = await self._pg.fetch("SELECT name FROM prompts")
        for row in prompt_rows:
            await self.sync_prompt_to_redis(row["name"])

    async def list_teams(self) -> List[Dict[str, Any]]:
        rows = await self._pg.fetch(
            """
            SELECT id::text, name, routing_policy, budget_inr::float, spent_inr::float,
                   token_limit, tokens_used, blocked_topics, shadow_config, ab_config,
                   cache_similarity_threshold::float, cache_ttl_seconds, created_at
            FROM teams ORDER BY created_at DESC
            """
        )
        return [dict(r) for r in rows]

    async def create_team_with_key(
        self,
        name: str,
        routing_policy: str,
        budget_inr: float,
        token_limit: int,
        rpm_limit: int,
        blocked_topics: List[str],
        shadow_config: Dict[str, Any],
        ab_config: Dict[str, Any],
        threshold: float,
        ttl: int,
        key_prefix: str,
        key_hash: str,
    ) -> Dict[str, Any]:
        async with self._pg.acquire() as conn:
            async with conn.transaction():
                team_row = await conn.fetchrow(
                    """
                    INSERT INTO teams (
                        name, routing_policy, budget_inr, token_limit, blocked_topics,
                        shadow_config, ab_config, cache_similarity_threshold, cache_ttl_seconds
                    )
                    VALUES ($1, $2, $3, $4, $5::jsonb, $6::jsonb, $7::jsonb, $8, $9)
                    RETURNING id::text, name, routing_policy, budget_inr::float, spent_inr::float,
                              token_limit, tokens_used, blocked_topics, shadow_config, ab_config,
                              cache_similarity_threshold::float, cache_ttl_seconds
                    """,
                    name,
                    routing_policy,
                    budget_inr,
                    token_limit,
                    json.dumps(blocked_topics),
                    json.dumps(shadow_config),
                    json.dumps(ab_config),
                    threshold,
                    ttl,
                )
                team_id = team_row["id"]
                await conn.execute(
                    """
                    INSERT INTO api_keys (team_id, label, key_prefix, key_hash, rpm_limit)
                    VALUES ($1::uuid, 'default', $2, $3, $4)
                    """,
                    team_id,
                    key_prefix,
                    key_hash,
                    rpm_limit,
                )
        await self.sync_team_to_redis(team_id)
        await self.sync_key_to_redis(key_hash, team_id, rpm_limit, True)
        return dict(team_row)

    async def update_team(self, team_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        row = await self._pg.fetchrow(
            """
            UPDATE teams
            SET
                routing_policy = COALESCE($2, routing_policy),
                budget_inr = COALESCE($3, budget_inr),
                token_limit = COALESCE($4, token_limit),
                blocked_topics = COALESCE($5::jsonb, blocked_topics),
                shadow_config = COALESCE($6::jsonb, shadow_config),
                ab_config = COALESCE($7::jsonb, ab_config),
                cache_similarity_threshold = COALESCE($8, cache_similarity_threshold),
                cache_ttl_seconds = COALESCE($9, cache_ttl_seconds)
            WHERE id = $1::uuid
            RETURNING id::text, name, routing_policy, budget_inr::float, spent_inr::float,
                      token_limit, tokens_used, blocked_topics, shadow_config, ab_config,
                      cache_similarity_threshold::float, cache_ttl_seconds
            """,
            team_id,
            updates.get("routing_policy"),
            updates.get("budget_inr"),
            updates.get("token_limit"),
            json.dumps(updates["blocked_topics"]) if "blocked_topics" in updates else None,
            json.dumps(updates["shadow_config"]) if "shadow_config" in updates else None,
            json.dumps(updates["ab_config"]) if "ab_config" in updates else None,
            updates.get("cache_similarity_threshold"),
            updates.get("cache_ttl_seconds"),
        )
        if not row:
            return None
        await self.sync_team_to_redis(team_id)
        return dict(row)

    async def create_api_key(
        self, team_id: str, label: str, key_prefix: str, key_hash: str, rpm_limit: int
    ) -> Dict[str, Any]:
        row = await self._pg.fetchrow(
            """
            INSERT INTO api_keys (team_id, label, key_prefix, key_hash, rpm_limit)
            VALUES ($1::uuid, $2, $3, $4, $5)
            RETURNING id::text, team_id::text, label, key_prefix, rpm_limit, is_active, created_at
            """,
            team_id,
            label,
            key_prefix,
            key_hash,
            rpm_limit,
        )
        await self.sync_key_to_redis(key_hash, team_id, rpm_limit, True)
        return dict(row)

    async def list_keys(self, team_id: Optional[str] = None) -> List[Dict[str, Any]]:
        if team_id:
            rows = await self._pg.fetch(
                """
                SELECT id::text, team_id::text, label, key_prefix, rpm_limit, is_active, created_at
                FROM api_keys WHERE team_id = $1::uuid ORDER BY created_at DESC
                """,
                team_id,
            )
        else:
            rows = await self._pg.fetch(
                """
                SELECT id::text, team_id::text, label, key_prefix, rpm_limit, is_active, created_at
                FROM api_keys ORDER BY created_at DESC
                """
            )
        return [dict(r) for r in rows]

    async def revoke_key(self, key_id: str) -> bool:
        row = await self._pg.fetchrow(
            """
            UPDATE api_keys SET is_active = FALSE
            WHERE id = $1::uuid
            RETURNING key_hash, team_id::text, rpm_limit
            """,
            key_id,
        )
        if not row:
            return False
        await self.sync_key_to_redis(row["key_hash"], row["team_id"], int(row["rpm_limit"]), False)
        return True

    async def list_prompts(self) -> List[Dict[str, Any]]:
        rows = await self._pg.fetch(
            """
            SELECT p.id::text AS prompt_id, p.name, p.description, p.active_version,
                   pv.version, pv.system_template, pv.user_template, pv.variables_json, pv.is_promoted, pv.created_at
            FROM prompts p
            JOIN prompt_versions pv ON pv.prompt_id = p.id
            ORDER BY p.name ASC, pv.version DESC
            """
        )
        return [dict(r) for r in rows]

    async def create_prompt_version(
        self,
        name: str,
        description: str,
        system_template: str,
        user_template: str,
        variables: List[str],
        promote: bool,
    ) -> Dict[str, Any]:
        async with self._pg.acquire() as conn:
            async with conn.transaction():
                prompt_row = await conn.fetchrow(
                    """
                    INSERT INTO prompts (name, description, active_version)
                    VALUES ($1, $2, 1)
                    ON CONFLICT (name) DO UPDATE SET description = COALESCE(NULLIF($2, ''), prompts.description)
                    RETURNING id::text, active_version
                    """,
                    name,
                    description,
                )
                prompt_id = prompt_row["id"]
                max_ver = await conn.fetchval(
                    "SELECT COALESCE(MAX(version), 0) FROM prompt_versions WHERE prompt_id = $1::uuid",
                    prompt_id,
                )
                new_ver = int(max_ver) + 1
                if promote:
                    await conn.execute(
                        "UPDATE prompt_versions SET is_promoted = FALSE WHERE prompt_id = $1::uuid",
                        prompt_id,
                    )
                    await conn.execute(
                        "UPDATE prompts SET active_version = $2 WHERE id = $1::uuid",
                        prompt_id,
                        new_ver,
                    )
                ver_row = await conn.fetchrow(
                    """
                    INSERT INTO prompt_versions (prompt_id, version, system_template, user_template, variables_json, is_promoted)
                    VALUES ($1::uuid, $2, $3, $4, $5::jsonb, $6)
                    RETURNING id::text, version, system_template, user_template, variables_json, is_promoted, created_at
                    """,
                    prompt_id,
                    new_ver,
                    system_template,
                    user_template,
                    json.dumps(variables),
                    promote,
                )
        await self.sync_prompt_to_redis(name)
        return {"name": name, **dict(ver_row)}

    async def promote_prompt_version(self, name: str, version: int) -> bool:
        async with self._pg.acquire() as conn:
            async with conn.transaction():
                prompt_id = await conn.fetchval("SELECT id::text FROM prompts WHERE name = $1", name)
                if not prompt_id:
                    return False
                exists = await conn.fetchval(
                    "SELECT 1 FROM prompt_versions WHERE prompt_id = $1::uuid AND version = $2",
                    prompt_id,
                    version,
                )
                if not exists:
                    return False
                await conn.execute(
                    "UPDATE prompt_versions SET is_promoted = (version = $2) WHERE prompt_id = $1::uuid",
                    prompt_id,
                    version,
                )
                await conn.execute(
                    "UPDATE prompts SET active_version = $2 WHERE id = $1::uuid",
                    prompt_id,
                    version,
                )
        await self.sync_prompt_to_redis(name)
        return True

    async def create_eval_run(
        self,
        dataset_name: str,
        prompt_name: str,
        versions: List[int],
        models: List[str],
        items: Optional[List[Dict[str, Any]]],
    ) -> Dict[str, Any]:
        default_items = items or [
            {
                "query": "My order TMT-101 was 55 minutes late, can I get a refund?",
                "customer_tier": "gold",
                "expected": "Eligible for full delayed-order refund under Tomato gold policy.",
            },
            {
                "query": "Order TMT-102 arrived 10 mins late, do I qualify for a delay refund?",
                "customer_tier": "standard",
                "expected": "10 minutes delay is within 30 minutes; not eligible for delay refund.",
            },
        ]
        async with self._pg.acquire() as conn:
            async with conn.transaction():
                ds_id = await conn.fetchval(
                    """
                    INSERT INTO eval_datasets (name, items_json)
                    VALUES ($1, $2::jsonb)
                    ON CONFLICT (name) DO UPDATE SET items_json = EXCLUDED.items_json
                    RETURNING id::text
                    """,
                    dataset_name,
                    json.dumps(default_items),
                )
                run_row = await conn.fetchrow(
                    """
                    INSERT INTO eval_runs (dataset_id, prompt_name, versions_json, models_json, status)
                    VALUES ($1::uuid, $2, $3::jsonb, $4::jsonb, 'pending')
                    RETURNING id::text, prompt_name, versions_json, models_json, status, created_at
                    """,
                    ds_id,
                    prompt_name,
                    json.dumps(versions),
                    json.dumps(models),
                )
        await self._redis.lpush("tomato:eval_queue", run_row["id"])
        return dict(run_row)

    async def list_eval_runs(self) -> List[Dict[str, Any]]:
        rows = await self._pg.fetch(
            """
            SELECT r.id::text, d.name AS dataset_name, r.prompt_name, r.versions_json, r.models_json,
                   r.status, r.summary_json, r.created_at, r.completed_at
            FROM eval_runs r
            JOIN eval_datasets d ON d.id = r.dataset_id
            ORDER BY r.created_at DESC
            LIMIT 30
            """
        )
        return [dict(r) for r in rows]

    async def list_orders(self) -> List[Dict[str, Any]]:
        rows = await self._pg.fetch(
            """
            SELECT id::text, order_code, customer_name, customer_tier, item_summary,
                   amount_inr::float, order_status, delivery_delay_mins, refund_status, refund_reason
            FROM orders ORDER BY order_code ASC
            """
        )
        return [dict(r) for r in rows]
