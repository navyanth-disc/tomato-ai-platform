/**
 * [ZONE: frontend | LAYER: integration] frontend/integration/useTomatoHooks.ts
 * Role: TanStack Query hooks for all Admin Control Plane reads and mutations.
 * Pre-Flow (Upstream): UI components in frontend/logic/AdminDashboard.tsx and state in frontend/orchestration/uiStore.ts.
 * Functional Flow (This File): Fetches/mutates /api/bff/teams, /prompts, /evals, /traces, /orders, /overview, /experiments (zero direct backend calls).
 * Post-Flow (Downstream): Next.js /api/bff/* rewrite (next.config.ts) -> gateway_services/bff_zod_barrier (:3001).
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useUiStore } from "../orchestration/uiStore";

const BFF_BASE = process.env.NEXT_PUBLIC_BFF_BASE_URL ?? "";

export interface TeamRecord {
  id: string;
  name: string;
  routing_policy: "cheapest" | "fastest" | "best_quality";
  budget_inr: number;
  spent_inr: number;
  token_limit: number;
  tokens_used: number;
  blocked_topics: string[];
  cache_similarity_threshold: number;
  cache_ttl_seconds: number;
}

export interface OverviewMetrics {
  total_requests: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  gateway_p95_ms: number;
  error_rate_pct: number;
  cache_hit_rate_pct: number;
  fallback_count: number;
  total_spend_inr: number;
  spend_by_team: Array<{ team_id: string; requests: number; spend_inr: number; p95_latency_ms: number }>;
}

export interface PromptVersionRow {
  prompt_id: string;
  name: string;
  description: string;
  active_version: number;
  version: number;
  system_template: string;
  user_template: string;
  is_promoted: boolean;
}

export interface EvalRunRow {
  id: string;
  dataset_name: string;
  prompt_name: string;
  status: string;
  summary_json: {
    comparisons?: Array<{
      version: number;
      model: string;
      accuracy?: number;
      p50_latency_ms?: number;
      p95_latency_ms?: number;
      total_cost_inr?: number;
    }>;
  };
}

export interface TraceRecord {
  trace_id: string;
  team_id: string;
  provider: string;
  model: string;
  route_policy: string;
  latency_ms: number;
  gateway_overhead_ms: number;
  cost_inr: number;
  cache_hit: boolean;
  fallback_used: boolean;
  is_shadow: boolean;
  ab_variant?: string | null;
  status_code: number;
  redacted_prompt: string;
}

export interface OrderRecord {
  id: string;
  order_code: string;
  customer_name: string;
  customer_tier: string;
  item_summary: string;
  amount_inr: number;
  order_status: string;
  delivery_delay_mins: number;
  refund_status: string;
  refund_reason?: string | null;
}

async function bffFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BFF_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: "Request failed" }));
    throw new Error(typeof err.error === "string" ? err.error : `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

/** Custom hook: live platform overview telemetry (M7). */
export function useOverviewMetrics() {
  const refreshMs = useUiStore((s) => s.autoRefreshMs);
  return useQuery({
    queryKey: ["overview-metrics"],
    queryFn: () => bffFetch<OverviewMetrics>("/api/bff/metrics/overview"),
    refetchInterval: refreshMs,
  });
}

/** Custom hook: teams list + create mutation (G1). */
export function useTeams() {
  return useQuery({
    queryKey: ["teams"],
    queryFn: () => bffFetch<{ teams: TeamRecord[] }>("/api/bff/teams"),
  });
}

export function useCreateTeam() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      name: string;
      routing_policy: "cheapest" | "fastest" | "best_quality";
      budget_inr: number;
      rpm_limit: number;
      blocked_topics: string[];
    }) => bffFetch<{ team: TeamRecord; api_key: string }>("/api/bff/teams", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["teams"] }),
  });
}

/** Custom hook: prompt versions + zero-deploy promotion (M6). */
export function usePrompts() {
  return useQuery({
    queryKey: ["prompts"],
    queryFn: () => bffFetch<{ prompts: PromptVersionRow[] }>("/api/bff/prompts"),
  });
}

export function usePromotePrompt() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ name, version }: { name: string; version: number }) =>
      bffFetch<{ promoted: boolean }>(`/api/bff/prompts/${encodeURIComponent(name)}/promote/${version}`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["prompts"] }),
  });
}

/** Custom hook: offline RAGAS eval runs + trigger (M6). */
export function useEvals() {
  return useQuery({
    queryKey: ["evals"],
    queryFn: () => bffFetch<{ eval_runs: EvalRunRow[] }>("/api/bff/evals"),
    refetchInterval: 5000,
  });
}

export function useTriggerEval() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { dataset_name: string; prompt_name: string; versions: number[]; models: string[] }) =>
      bffFetch("/api/bff/evals", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["evals"] }),
  });
}

/** Custom hook: recent OpenSearch traces + G3/A-B experiments + M8 orders. */
export function useTraces() {
  const refreshMs = useUiStore((s) => s.autoRefreshMs);
  return useQuery({
    queryKey: ["traces"],
    queryFn: () => bffFetch<{ traces: TraceRecord[] }>("/api/bff/traces"),
    refetchInterval: refreshMs,
  });
}

export function useExperiments() {
  return useQuery({
    queryKey: ["experiments"],
    queryFn: () =>
      bffFetch<{
        ab_variants: Array<{ variant: string; requests: number; avg_latency_ms: number; spend_inr: number; errors: number }>;
        shadow_comparison: Array<{ is_shadow: boolean; requests: number; avg_latency_ms: number; spend_inr: number }>;
      }>("/api/bff/metrics/experiments"),
    refetchInterval: 6000,
  });
}

export function useOrders() {
  return useQuery({
    queryKey: ["orders"],
    queryFn: () => bffFetch<{ orders: OrderRecord[] }>("/api/bff/orders"),
    refetchInterval: 6000,
  });
}

