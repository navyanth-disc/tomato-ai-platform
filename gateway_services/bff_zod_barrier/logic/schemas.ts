/**
 * [ZONE: gateway_services | LAYER: logic] gateway_services/bff_zod_barrier/logic/schemas.ts
 * Role: Strict Zod validation schemas for all Admin/Control Plane BFF payloads.
 * Pre-Flow (Upstream): Incoming JSON bodies from frontend (/api/bff/*) received by bff_zod_barrier/orchestration/server.ts.
 * Functional Flow (This File): Validates team creation/updates, API key creation, prompt creation, eval triggers, shadow/A-B configs with .strict() rejection of unknown keys.
 * Post-Flow (Downstream): Validated payloads passed to bff_zod_barrier/integration/controlPlaneClient.ts.
 */
import { z } from "zod";

export const RoutingPolicySchema = z.enum(["cheapest", "fastest", "best_quality"]);

export const ShadowConfigSchema = z
  .object({
    enabled: z.boolean().default(false),
    candidate_model: z.string().nullable().default(null),
    sample_rate: z.number().min(0).max(1).default(0),
  })
  .strict();

export const ABConfigSchema = z
  .object({
    enabled: z.boolean().default(false),
    variant_a: z.string().nullable().default(null),
    variant_b: z.string().nullable().default(null),
    split_b_percent: z.number().int().min(0).max(100).default(0),
  })
  .strict();

export const TeamCreateInputSchema = z
  .object({
    name: z.string().min(2).max(80),
    routing_policy: RoutingPolicySchema.default("cheapest"),
    budget_inr: z.number().positive().max(10000000).default(1000),
    token_limit: z.number().int().positive().default(1000000),
    rpm_limit: z.number().int().positive().max(100000).default(60),
    blocked_topics: z.array(z.string().min(1).max(60)).default([]),
    shadow_config: ShadowConfigSchema.optional(),
    ab_config: ABConfigSchema.optional(),
    cache_similarity_threshold: z.number().min(0.5).max(0.999).default(0.92),
    cache_ttl_seconds: z.number().int().min(10).max(604800).default(3600),
  })
  .strict();

export const TeamUpdateInputSchema = z
  .object({
    routing_policy: RoutingPolicySchema.optional(),
    budget_inr: z.number().positive().optional(),
    token_limit: z.number().int().positive().optional(),
    blocked_topics: z.array(z.string().min(1).max(60)).optional(),
    shadow_config: ShadowConfigSchema.optional(),
    ab_config: ABConfigSchema.optional(),
    cache_similarity_threshold: z.number().min(0.5).max(0.999).optional(),
    cache_ttl_seconds: z.number().int().min(10).max(604800).optional(),
  })
  .strict();

export const ApiKeyCreateInputSchema = z
  .object({
    team_id: z.string().uuid(),
    label: z.string().min(1).max(64).default("default"),
    rpm_limit: z.number().int().positive().max(100000).default(60),
  })
  .strict();

export const PromptCreateInputSchema = z
  .object({
    name: z.string().min(2).max(80),
    description: z.string().max(240).default(""),
    system_template: z.string().min(1),
    user_template: z.string().default("{{query}}"),
    variables: z.array(z.string()).default(["query"]),
    promote: z.boolean().default(false),
  })
  .strict();

export const EvalTriggerInputSchema = z
  .object({
    dataset_name: z.string().min(2).max(80),
    prompt_name: z.string().min(2).max(80),
    versions: z.array(z.number().int().positive()).min(1).max(4).default([1, 2]),
    models: z.array(z.string().min(2)).min(1).max(4).default(["gemini-2.5-flash", "llama-3.1-8b-instant"]),
  })
  .strict();

