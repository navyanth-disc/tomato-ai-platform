-- [ZONE: backend | LAYER: datastores] backend/datastores/postgres/init.sql
-- Role: PostgreSQL Schema (Control Plane + Prompt Registry + Mock Orders DB)
-- Pre-Flow (Upstream): Executed on Postgres container initialization; validated by .agents/skills/database-schema-validator/scripts/validate_schema.py.
-- Functional Flow (This File): Defines teams, api_keys, prompts, prompt_versions, eval_datasets, eval_runs, and orders (including shadow_config & ab_config).
-- Post-Flow (Downstream): Queried/updated by control_plane, eval_runner, trace_pipeline, refund_agent, and mcp_analytics.

-- Tomato AI Platform — PostgreSQL Schema (Control Plane + Prompt Registry + Mock Orders DB)
-- Validated against .agents/database-schema-validator/scripts/validate_schema.py

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Product teams using the gateway
CREATE TABLE teams (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    routing_policy TEXT NOT NULL DEFAULT 'cheapest' CHECK (routing_policy IN ('cheapest', 'fastest', 'best_quality')),
    budget_inr NUMERIC(12, 4) NOT NULL DEFAULT 1000.0000,
    spent_inr NUMERIC(12, 4) NOT NULL DEFAULT 0.0000,
    token_limit BIGINT NOT NULL DEFAULT 1000000,
    tokens_used BIGINT NOT NULL DEFAULT 0,
    blocked_topics JSONB NOT NULL DEFAULT '[]'::jsonb,
    shadow_config JSONB NOT NULL DEFAULT '{"enabled": false, "candidate_model": null, "sample_rate": 0.0}'::jsonb,
    ab_config JSONB NOT NULL DEFAULT '{"enabled": false, "variant_a": null, "variant_b": null, "split_b_percent": 0}'::jsonb,
    cache_similarity_threshold NUMERIC(4, 3) NOT NULL DEFAULT 0.920,
    cache_ttl_seconds INTEGER NOT NULL DEFAULT 3600,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Hashed API keys per team (raw keys are never stored)
CREATE TABLE api_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id UUID NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    label TEXT NOT NULL DEFAULT 'default',
    key_prefix TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    rpm_limit INTEGER NOT NULL DEFAULT 60,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_api_keys_team_id ON api_keys(team_id);

-- 3. Prompt registry (M6)
CREATE TABLE prompts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    active_version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE prompt_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    prompt_id UUID NOT NULL REFERENCES prompts(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    system_template TEXT NOT NULL,
    user_template TEXT NOT NULL DEFAULT '{{query}}',
    variables_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_promoted BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (prompt_id, version)
);

-- 4. Eval datasets and comparison runs (M6 + RAGAS)
CREATE TABLE eval_datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    items_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE eval_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES eval_datasets(id) ON DELETE CASCADE,
    prompt_name TEXT NOT NULL,
    versions_json JSONB NOT NULL DEFAULT '[1, 2]'::jsonb,
    models_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

-- 5. Mock Orders DB for M8 Reference Refund-Resolution Agent
CREATE TABLE orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_code TEXT NOT NULL UNIQUE,
    customer_name TEXT NOT NULL,
    customer_tier TEXT NOT NULL DEFAULT 'standard' CHECK (customer_tier IN ('standard', 'gold', 'vip')),
    item_summary TEXT NOT NULL,
    amount_inr NUMERIC(10, 2) NOT NULL,
    order_status TEXT NOT NULL CHECK (order_status IN ('preparing', 'out_for_delivery', 'delivered', 'cancelled', 'refunded')),
    delivery_delay_mins INTEGER NOT NULL DEFAULT 0,
    refund_status TEXT NOT NULL DEFAULT 'none' CHECK (refund_status IN ('none', 'requested', 'approved', 'rejected')),
    refund_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Seed initial reference data for Prompt Registry (M6) and Mock Orders (M8)
INSERT INTO prompts (name, description, active_version)
VALUES ('refund_resolution', 'Tomato refund policy assistant prompt', 1)
ON CONFLICT (name) DO NOTHING;

INSERT INTO prompt_versions (prompt_id, version, system_template, user_template, variables_json, is_promoted)
SELECT
    p.id,
    1,
    'You are Tomato Support AI. Answer refund questions clearly for tier={{customer_tier}}.',
    '{{query}}',
    '["customer_tier", "query"]'::jsonb,
    TRUE
FROM prompts p
WHERE p.name = 'refund_resolution'
ON CONFLICT (prompt_id, version) DO NOTHING;

INSERT INTO prompt_versions (prompt_id, version, system_template, user_template, variables_json, is_promoted)
SELECT
    p.id,
    2,
    'You are Tomato Refund Resolution Specialist. Verify order eligibility via tools, quote exact INR policy rules for tier={{customer_tier}}, and respond concisely.',
    '{{query}}',
    '["customer_tier", "query"]'::jsonb,
    FALSE
FROM prompts p
WHERE p.name = 'refund_resolution'
ON CONFLICT (prompt_id, version) DO NOTHING;

INSERT INTO orders (order_code, customer_name, customer_tier, item_summary, amount_inr, order_status, delivery_delay_mins, refund_status)
VALUES
    ('TMT-101', 'Aarav Sharma', 'gold', '2x Paneer Biryani, 1x Masala Chaas', 640.00, 'delivered', 55, 'none'),
    ('TMT-102', 'Priya Nair', 'standard', '1x Margherita Pizza', 380.00, 'delivered', 10, 'none'),
    ('TMT-103', 'Vikram Rao', 'vip', '3x Butter Chicken Combo', 1290.00, 'cancelled', 0, 'requested'),
    ('TMT-104', 'Neha Verma', 'standard', '1x Cold Coffee, 1x Veg Wrap', 295.00, 'out_for_delivery', 48, 'none')
ON CONFLICT (order_code) DO NOTHING;

