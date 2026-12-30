"""
[ZONE: backend | LAYER: logic] backend/control_plane/logic/models.py
Role: Pure business logic and Pydantic contracts for Control Plane.
Pre-Flow (Upstream): Incoming JSON payloads on /internal/* endpoints in control_plane/orchestration/main.py.
Functional Flow (This File): Defines strict Pydantic schemas (TeamCreate, TeamUpdate, ShadowConfig, ABConfig, PromptVersionCreate, EvalRunCreate).
Post-Flow (Downstream): Validated domain models passed into postgres_repo.py and auth.py.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

RoutingPolicy = Literal["cheapest", "fastest", "best_quality"]


class ShadowConfig(BaseModel):
    enabled: bool = False
    candidate_model: Optional[str] = None
    sample_rate: float = Field(default=0.0, ge=0.0, le=1.0)


class ABConfig(BaseModel):
    enabled: bool = False
    variant_a: Optional[str] = None
    variant_b: Optional[str] = None
    split_b_percent: int = Field(default=0, ge=0, le=100)


class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    routing_policy: RoutingPolicy = "cheapest"
    budget_inr: float = Field(default=1000.0, gt=0.0, le=10000000.0)
    token_limit: int = Field(default=1000000, gt=0)
    rpm_limit: int = Field(default=60, gt=0, le=100000)
    blocked_topics: List[str] = Field(default_factory=list)
    shadow_config: ShadowConfig = Field(default_factory=ShadowConfig)
    ab_config: ABConfig = Field(default_factory=ABConfig)
    cache_similarity_threshold: float = Field(default=0.92, ge=0.5, le=0.999)
    cache_ttl_seconds: int = Field(default=3600, ge=10, le=604800)


class TeamUpdate(BaseModel):
    routing_policy: Optional[RoutingPolicy] = None
    budget_inr: Optional[float] = Field(default=None, gt=0.0)
    token_limit: Optional[int] = Field(default=None, gt=0)
    blocked_topics: Optional[List[str]] = None
    shadow_config: Optional[ShadowConfig] = None
    ab_config: Optional[ABConfig] = None
    cache_similarity_threshold: Optional[float] = Field(default=None, ge=0.5, le=0.999)
    cache_ttl_seconds: Optional[int] = Field(default=None, ge=10, le=604800)


class ApiKeyCreate(BaseModel):
    team_id: str
    label: str = Field(default="default", min_length=1, max_length=64)
    rpm_limit: int = Field(default=60, gt=0, le=100000)


class PromptVersionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = ""
    system_template: str = Field(min_length=1)
    user_template: str = "{{query}}"
    variables: List[str] = Field(default_factory=lambda: ["query"])
    promote: bool = False


class EvalRunCreate(BaseModel):
    dataset_name: str = Field(min_length=2, max_length=80)
    prompt_name: str = Field(min_length=2, max_length=80)
    versions: List[int] = Field(default_factory=lambda: [1, 2], min_length=1, max_length=4)
    models: List[str] = Field(
        default_factory=lambda: ["gemini-2.5-flash", "llama-3.1-8b-instant"],
        min_length=1,
        max_length=4,
    )
    items: Optional[List[Dict[str, Any]]] = None
