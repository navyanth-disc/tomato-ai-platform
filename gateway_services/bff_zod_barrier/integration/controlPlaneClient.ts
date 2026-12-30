/**
 * [ZONE: gateway_services | LAYER: integration] gateway_services/bff_zod_barrier/integration/controlPlaneClient.ts
 * Role: Internal HTTP client bridging BFF barrier to backend Control Plane (with local demo fallback).
 * Pre-Flow (Upstream): Zod-validated requests from bff_zod_barrier/orchestration/server.ts.
 * Functional Flow (This File): Attaches X-Internal-Token header and forwards to CONTROL_PLANE_URL (/internal/*), or serves in-memory/gateway demo data when TOMATO_LOCAL_DEMO=true.
 * Post-Flow (Downstream): backend/control_plane/orchestration/main.py (:8001) or llm_gateway (:8000) in demo mode.
 */
import crypto from "node:crypto";

const CONTROL_PLANE_URL = process.env.CONTROL_PLANE_URL ?? "http://control-plane:8001";
const INTERNAL_ADMIN_TOKEN = process.env.INTERNAL_ADMIN_TOKEN ?? "change-me-to-a-long-random-secret";
const LOCAL_DEMO = (process.env.TOMATO_LOCAL_DEMO ?? "false").toLowerCase() === "true";
const GATEWAY_DEMO_URL = process.env.GATEWAY_DEMO_URL ?? "http://127.0.0.1:8000";

const demoTeams: Array<Record<string, unknown>> = [
  {
    id: "11111111-1111-1111-1111-111111111111",
    name: "customer-support-ai",
    routing_policy: "fastest",
    budget_inr: 5000,
    spent_inr: 412.35,
    token_limit: 2000000,
    tokens_used: 318400,
    blocked_topics: ["crypto", "politics"],
    cache_similarity_threshold: 0.92,
    cache_ttl_seconds: 3600,
  },
  {
    id: "22222222-2222-2222-2222-222222222222",
    name: "refund-resolution-agent",
    routing_policy: "best_quality",
    budget_inr: 3500,
    spent_inr: 184.9,
    token_limit: 1500000,
    tokens_used: 142100,
    blocked_topics: ["competitors"],
    cache_similarity_threshold: 0.92,
    cache_ttl_seconds: 3600,
  },
];

const demoPrompts: Array<Record<string, unknown>> = [
  {
    prompt_id: "p1",
    name: "refund_resolution",
    description: "Tomato refund policy assistant prompt",
    active_version: 2,
    version: 2,
    system_template:
      "You are Tomato Refund Resolution Specialist. Verify order eligibility via tools and quote INR policy rules for tier={{customer_tier}}.",
    user_template: "{{query}}",
    is_promoted: true,
  },
  {
    prompt_id: "p1",
    name: "refund_resolution",
    description: "Tomato refund policy assistant prompt",
    active_version: 2,
    version: 1,
    system_template: "You are Tomato Support AI. Answer refund questions clearly for tier={{customer_tier}}.",
    user_template: "{{query}}",
    is_promoted: false,
  },
];

const demoEvals: Array<Record<string, unknown>> = [
  {
    id: "eval-demo-1",
    dataset_name: "refund-baseline-v1",
    prompt_name: "refund_resolution",
    status: "completed",
    summary_json: {
      comparisons: [
        { version: 1, model: "gemini-2.5-flash", accuracy: 0.78, p50_latency_ms: 410, p95_latency_ms: 690, total_cost_inr: 0.42 },
        { version: 2, model: "gemini-2.5-flash", accuracy: 0.94, p50_latency_ms: 390, p95_latency_ms: 640, total_cost_inr: 0.38 },
        { version: 1, model: "llama-3.1-8b-instant", accuracy: 0.74, p50_latency_ms: 195, p95_latency_ms: 310, total_cost_inr: 0.14 },
        { version: 2, model: "llama-3.1-8b-instant", accuracy: 0.91, p50_latency_ms: 185, p95_latency_ms: 295, total_cost_inr: 0.12 },
      ],
    },
  },
];

const demoOrders: Array<Record<string, unknown>> = [
  { id: "o1", order_code: "TMT-101", customer_name: "Aarav Sharma", customer_tier: "gold", item_summary: "2x Paneer Biryani", amount_inr: 640, order_status: "refunded", delivery_delay_mins: 55, refund_status: "approved" },
  { id: "o2", order_code: "TMT-102", customer_name: "Priya Nair", customer_tier: "standard", item_summary: "1x Margherita Pizza", amount_inr: 380, order_status: "delivered", delivery_delay_mins: 10, refund_status: "none" },
  { id: "o3", order_code: "TMT-103", customer_name: "Vikram Rao", customer_tier: "vip", item_summary: "3x Butter Chicken Combo", amount_inr: 1290, order_status: "cancelled", delivery_delay_mins: 0, refund_status: "requested" },
  { id: "o4", order_code: "TMT-104", customer_name: "Neha Verma", customer_tier: "standard", item_summary: "1x Cold Coffee, 1x Wrap", amount_inr: 295, order_status: "out_for_delivery", delivery_delay_mins: 48, refund_status: "none" },
];

async function handleLocalDemo(
  path: string,
  method: "GET" | "POST" | "PATCH" | "DELETE",
  body?: Record<string, unknown>
): Promise<{ status: number; data: unknown }> {
  if (path === "/internal/teams" && method === "GET") return { status: 200, data: { teams: demoTeams } };
  if (path === "/internal/teams" && method === "POST" && body) {
    const team = { id: crypto.randomUUID(), spent_inr: 0, tokens_used: 0, token_limit: 1000000, cache_similarity_threshold: 0.92, cache_ttl_seconds: 3600, ...body };
    demoTeams.unshift(team);
    const gwRes = await fetch(`${GATEWAY_DEMO_URL}/api/eval/team`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rpm: body.rpm_limit ?? 60, budget_inr: body.budget_inr ?? 1000, blocked_topics: body.blocked_topics ?? [] }),
    }).catch(() => null);
    const gwJson = gwRes && gwRes.ok ? ((await gwRes.json()) as { api_key?: string }) : null;
    return { status: 201, data: { team, api_key: gwJson?.api_key ?? `tmt_demo_${crypto.randomBytes(10).toString("hex")}` } };
  }
  if (path === "/internal/prompts" && method === "GET") return { status: 200, data: { prompts: demoPrompts } };
  if (path.startsWith("/internal/prompts/") && method === "POST") {
    const parts = path.split("/");
    const name = decodeURIComponent(parts[3] ?? "");
    const ver = Number(parts[5] ?? 1);
    for (const p of demoPrompts) {
      if (p.name === name) {
        p.active_version = ver;
        p.is_promoted = p.version === ver;
      }
    }
    return { status: 200, data: { promoted: true, prompt_name: name, active_version: ver } };
  }
  if (path === "/internal/evals" && method === "GET") return { status: 200, data: { eval_runs: demoEvals } };
  if (path === "/internal/evals" && method === "POST" && body) {
    const run = { id: crypto.randomUUID(), status: "completed", summary_json: demoEvals[0]?.summary_json, ...body };
    demoEvals.unshift(run);
    return { status: 201, data: { eval_run: run } };
  }
  if (path === "/internal/orders") return { status: 200, data: { orders: demoOrders } };
  if (path === "/internal/metrics/experiments") {
    return {
      status: 200,
      data: {
        ab_variants: [
          { variant: "A", requests: 142, avg_latency_ms: 340, spend_inr: 24.5, errors: 1 },
          { variant: "B", requests: 38, avg_latency_ms: 215, spend_inr: 4.8, errors: 0 },
        ],
        shadow_comparison: [
          { is_shadow: false, requests: 180, avg_latency_ms: 312, spend_inr: 29.3 },
          { is_shadow: true, requests: 18, avg_latency_ms: 228, spend_inr: 2.1 },
        ],
      },
    };
  }
  // Live telemetry pulled straight from Gateway's live Redis/InMemory state!
  const gwState = await fetch(`${GATEWAY_DEMO_URL}/api/backend/state`).then((r) => r.json()).catch(() => null) as
    | { cache_hit_rate_pct?: number; recent_traces?: Array<Record<string, string>> }
    | null;
  const traces = (gwState?.recent_traces ?? []).map((t) => ({
    trace_id: t.trace_id ?? "",
    team_id: t.team_id ?? "",
    provider: t.provider ?? "groq",
    model: t.model ?? "llama-3.1-8b-instant",
    route_policy: t.route_policy ?? "cheapest",
    latency_ms: Number(t.latency_ms ?? 0),
    gateway_overhead_ms: Number(t.gateway_overhead_ms ?? 0),
    cost_inr: Number(t.cost_inr ?? 0),
    cache_hit: t.cache_hit === "true",
    fallback_used: t.fallback_used === "true",
    is_shadow: t.is_shadow === "true",
    status_code: Number(t.status_code ?? 200),
    redacted_prompt: t.redacted_prompt ?? "",
  }));

  if (path.startsWith("/internal/traces")) return { status: 200, data: { traces } };
  if (path === "/internal/metrics/overview") {
    const lats = traces.map((t) => t.latency_ms).sort((a, b) => a - b);
    const gws = traces.map((t) => t.gateway_overhead_ms).sort((a, b) => a - b);
    const p50 = lats.length ? lats[Math.floor((lats.length - 1) * 0.5)] ?? 0 : 18.4;
    const p95 = lats.length ? lats[Math.floor((lats.length - 1) * 0.95)] ?? 0 : 34.2;
    const gp95 = gws.length ? gws[Math.floor((gws.length - 1) * 0.95)] ?? 0 : 14.8;
    const spend = traces.reduce((s, t) => s + t.cost_inr, 0);
    return {
      status: 200,
      data: {
        total_requests: traces.length,
        p50_latency_ms: p50,
        p95_latency_ms: p95,
        gateway_p95_ms: gp95,
        error_rate_pct: 0,
        cache_hit_rate_pct: gwState?.cache_hit_rate_pct ?? 0,
        fallback_count: traces.filter((t) => t.fallback_used).length,
        total_spend_inr: spend,
        spend_by_team: demoTeams.map((tm) => ({
          team_id: String(tm.id),
          requests: Math.max(1, traces.length),
          spend_inr: Number(tm.spent_inr),
          p95_latency_ms: p95,
        })),
      },
    };
  }
  return { status: 200, data: {} };
}

export async function forwardToControlPlane(
  path: string,
  method: "GET" | "POST" | "PATCH" | "DELETE",
  body?: unknown
): Promise<{ status: number; data: unknown }> {
  if (LOCAL_DEMO) {
    return handleLocalDemo(path, method, (body as Record<string, unknown> | undefined) ?? undefined);
  }
  const res = await fetch(`${CONTROL_PLANE_URL}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      "X-Internal-Admin-Token": INTERNAL_ADMIN_TOKEN,
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  return { status: res.status, data };
}
