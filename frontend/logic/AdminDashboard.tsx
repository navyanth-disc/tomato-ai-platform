/**
 * [ZONE: frontend | LAYER: logic] frontend/logic/AdminDashboard.tsx
 * Role: Main TypeScript/React Admin Control Plane dashboard (Observability, Teams, Prompts, Traces, Orders).
 * Pre-Flow (Upstream): frontend/app/page.tsx, uiStore.ts (active tab/filters), and useTomatoHooks.ts (API data).
 * Functional Flow (This File): Renders 5 admin tabs, team/key creation forms, RAGAS eval triggers, and sanitizes text via displayGuard.ts.
 * Post-Flow (Downstream): Dispatches mutations via useTomatoHooks.ts -> /api/bff/* -> bff_zod_barrier.
 */
"use client";

import { useState, type FormEvent } from "react";
import { Activity, Cpu, Database, FlaskConical, KeyRound, ShieldCheck } from "lucide-react";
import {
  useCreateTeam,
  useEvals,
  useExperiments,
  useOrders,
  useOverviewMetrics,
  usePromotePrompt,
  usePrompts,
  useTeams,
  useTraces,
  useTriggerEval,
} from "../integration/useTomatoHooks";
import { useUiStore, type ActiveTab } from "../orchestration/uiStore";
import { sanitizeDisplayText } from "../security/displayGuard";
import { Badge, Button, Card } from "./ui";

const TABS: Array<{ id: ActiveTab; label: string; icon: typeof Activity }> = [
  { id: "overview", label: "Observability (M7)", icon: Activity },
  { id: "teams", label: "Teams & Budgets (G1)", icon: KeyRound },
  { id: "prompts", label: "Prompts & RAGAS (M6)", icon: FlaskConical },
  { id: "traces", label: "Live Traces", icon: Cpu },
  { id: "orders", label: "M8 Refund Orders", icon: Database },
];

export function AdminDashboard() {
  const { activeTab, setActiveTab, selectedTeamFilter, setSelectedTeamFilter } = useUiStore();
  const overview = useOverviewMetrics();
  const teamsQ = useTeams();
  const promptsQ = usePrompts();
  const evalsQ = useEvals();
  const tracesQ = useTraces();
  const expQ = useExperiments();
  const ordersQ = useOrders();

  const createTeam = useCreateTeam();
  const promotePrompt = usePromotePrompt();
  const triggerEval = useTriggerEval();

  const [teamName, setTeamName] = useState("");
  const [budgetInr, setBudgetInr] = useState("2500");
  const [rpmLimit, setRpmLimit] = useState("120");
  const [policy, setPolicy] = useState<"cheapest" | "fastest" | "best_quality">("cheapest");
  const [blockedTopics, setBlockedTopics] = useState("crypto,politics");
  const [issuedKey, setIssuedKey] = useState<string | null>(null);

  async function handleCreateTeam(e: FormEvent) {
    e.preventDefault();
    if (!teamName.trim()) return;
    const res = await createTeam.mutateAsync({
      name: teamName.trim(),
      routing_policy: policy,
      budget_inr: Number(budgetInr) || 1000,
      rpm_limit: Number(rpmLimit) || 60,
      blocked_topics: blockedTopics
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    });
    setIssuedKey(res.api_key);
    setTeamName("");
  }

  const m = overview.data;
  const filteredTraces = (tracesQ.data?.traces ?? []).filter(
    (t) => selectedTeamFilter === "all" || t.team_id === selectedTeamFilter
  );

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-4 md:p-8">
      <div className="max-w-7xl mx-auto space-y-6">
        <header className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
          <div>
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-6 h-6 text-indigo-400" />
              <h1 className="text-2xl font-bold tracking-tight">Tomato AI Control Plane</h1>
              <Badge variant="success">Zod BFF Protected</Badge>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Strict TypeScript React · shadcn/ui · TanStack Query · Zustand · Zero Direct Backend Calls
            </p>
          </div>
          <nav className="flex flex-wrap gap-2">
            {TABS.map((t) => {
              const Icon = t.icon;
              return (
                <Button
                  key={t.id}
                  variant={activeTab === t.id ? "primary" : "secondary"}
                  onClick={() => setActiveTab(t.id)}
                  className="gap-1.5"
                >
                  <Icon className="w-3.5 h-3.5" />
                  {t.label}
                </Button>
              );
            })}
          </nav>
        </header>

        {activeTab === "overview" && (
          <section className="space-y-4">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <Card className="p-4">
                <div className="text-xs text-slate-400">p50 / p95 Latency</div>
                <div className="text-xl font-bold font-mono mt-1">
                  {m?.p50_latency_ms ?? 0} / {m?.p95_latency_ms ?? 0} ms
                </div>
                <div className="text-xs text-emerald-400 mt-1">Gateway p95: {m?.gateway_p95_ms ?? 0} ms</div>
              </Card>
              <Card className="p-4">
                <div className="text-xs text-slate-400">Total Spend (₹)</div>
                <div className="text-xl font-bold font-mono mt-1">₹{m?.total_spend_inr?.toFixed(4) ?? "0.0000"}</div>
                <div className="text-xs text-slate-400 mt-1">{m?.total_requests ?? 0} total requests</div>
              </Card>
              <Card className="p-4">
                <div className="text-xs text-slate-400">Semantic Cache Hit Rate</div>
                <div className="text-xl font-bold font-mono mt-1 text-emerald-400">{m?.cache_hit_rate_pct ?? 0}%</div>
                <div className="text-xs text-slate-400 mt-1">Team-isolated Qdrant + L1 Redis</div>
              </Card>
              <Card className="p-4">
                <div className="text-xs text-slate-400">Error Rate / Fallbacks</div>
                <div className="text-xl font-bold font-mono mt-1">
                  {m?.error_rate_pct ?? 0}% / {m?.fallback_count ?? 0}
                </div>
                <div className="text-xs text-slate-400 mt-1">Auto-recovered via Breaker</div>
              </Card>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <Card className="p-4 space-y-3">
                <h2 className="text-sm font-semibold">Spend by Team (M7)</h2>
                <div className="space-y-2 text-xs font-mono">
                  {(m?.spend_by_team ?? []).length === 0 ? (
                    <div className="text-slate-500">No OpenSearch trace spend data yet.</div>
                  ) : (
                    m?.spend_by_team.map((row) => (
                      <div key={row.team_id} className="flex justify-between border-b border-slate-800 pb-1.5">
                        <span>{row.team_id.slice(0, 12)}</span>
                        <span>
                          {row.requests} req · ₹{row.spend_inr} · p95 {row.p95_latency_ms}ms
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </Card>

              <Card className="p-4 space-y-3">
                <h2 className="text-sm font-semibold">Shadow (G3) &amp; Online A/B Variants (Bonus)</h2>
                <div className="text-xs font-mono space-y-2">
                  {(expQ.data?.ab_variants ?? []).map((ab) => (
                    <div key={ab.variant} className="flex justify-between border-b border-slate-800 pb-1">
                      <Badge>Variant {ab.variant}</Badge>
                      <span>
                        {ab.requests} req · avg {ab.avg_latency_ms}ms · ₹{ab.spend_inr}
                      </span>
                    </div>
                  ))}
                  {(expQ.data?.shadow_comparison ?? []).map((sh, i) => (
                    <div key={i} className="flex justify-between border-b border-slate-800 pb-1">
                      <Badge variant={sh.is_shadow ? "warning" : "success"}>
                        {sh.is_shadow ? "Shadow" : "Live"}
                      </Badge>
                      <span>
                        {sh.requests} req · avg {sh.avg_latency_ms}ms · ₹{sh.spend_inr}
                      </span>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          </section>
        )}

        {activeTab === "teams" && (
          <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card className="p-4 space-y-3">
              <h2 className="text-sm font-semibold">Create Product Team &amp; Key</h2>
              <form onSubmit={handleCreateTeam} className="space-y-3 text-xs">
                <input
                  className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2"
                  placeholder="Team name (e.g. checkout-ai)"
                  value={teamName}
                  onChange={(e) => setTeamName(e.target.value)}
                />
                <div className="grid grid-cols-2 gap-2">
                  <input
                    className="rounded-lg bg-slate-950 border border-slate-800 px-3 py-2"
                    placeholder="Budget ₹"
                    value={budgetInr}
                    onChange={(e) => setBudgetInr(e.target.value)}
                  />
                  <input
                    className="rounded-lg bg-slate-950 border border-slate-800 px-3 py-2"
                    placeholder="RPM Limit"
                    value={rpmLimit}
                    onChange={(e) => setRpmLimit(e.target.value)}
                  />
                </div>
                <select
                  className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2"
                  value={policy}
                  onChange={(e) => setPolicy(e.target.value as "cheapest" | "fastest" | "best_quality")}
                >
                  <option value="cheapest">cheapest</option>
                  <option value="fastest">fastest</option>
                  <option value="best_quality">best_quality</option>
                </select>
                <input
                  className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2"
                  placeholder="Blocked topics (comma separated)"
                  value={blockedTopics}
                  onChange={(e) => setBlockedTopics(e.target.value)}
                />
                <Button type="submit" disabled={createTeam.isPending} className="w-full">
                  {createTeam.isPending ? "Creating..." : "Create Team & Issue API Key"}
                </Button>
              </form>
              {issuedKey && (
                <div className="p-2.5 rounded-lg bg-emerald-950/60 border border-emerald-700 text-xs font-mono break-all">
                  Issued once (copy now): {issuedKey}
                </div>
              )}
            </Card>

            <Card className="p-4 lg:col-span-2 space-y-3">
              <h2 className="text-sm font-semibold">Registered Teams (40-Team Control Plane)</h2>
              <div className="overflow-x-auto text-xs">
                <table className="w-full text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2">Team</th>
                      <th>Policy</th>
                      <th>Spend / Budget ₹</th>
                      <th>Blocked Topics</th>
                    </tr>
                  </thead>
                  <tbody className="font-mono">
                    {(teamsQ.data?.teams ?? []).map((tm) => (
                      <tr key={tm.id} className="border-b border-slate-800/60">
                        <td className="py-2">{sanitizeDisplayText(tm.name)}</td>
                        <td><Badge>{tm.routing_policy}</Badge></td>
                        <td>₹{tm.spent_inr.toFixed(2)} / ₹{tm.budget_inr.toFixed(0)}</td>
                        <td>{(tm.blocked_topics ?? []).join(", ") || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </section>
        )}

        {activeTab === "prompts" && (
          <section className="space-y-4">
            <Card className="p-4 space-y-3">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <h2 className="text-sm font-semibold">Prompt Registry (Zero-Deploy Promotion)</h2>
                <Button
                  variant="success"
                  onClick={() =>
                    triggerEval.mutate({
                      dataset_name: "refund-baseline-v1",
                      prompt_name: "refund_resolution",
                      versions: [1, 2],
                      models: ["gemini-2.5-flash", "llama-3.1-8b-instant"],
                    })
                  }
                >
                  Run RAGAS Eval: v1 vs v2
                </Button>
              </div>
              <div className="space-y-2 text-xs">
                {(promptsQ.data?.prompts ?? []).map((p) => (
                  <div key={`${p.name}-${p.version}`} className="p-3 rounded-lg bg-slate-950 border border-slate-800 flex items-center justify-between gap-4">
                    <div>
                      <div className="font-bold flex items-center gap-2">
                        {p.name} · v{p.version}
                        {p.is_promoted && <Badge variant="success">ACTIVE IN REDIS</Badge>}
                      </div>
                      <div className="text-slate-400 font-mono mt-1">{sanitizeDisplayText(p.system_template, 160)}</div>
                    </div>
                    {!p.is_promoted && (
                      <Button variant="secondary" onClick={() => promotePrompt.mutate({ name: p.name, version: p.version })}>
                        Promote v{p.version}
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            </Card>

            <Card className="p-4 space-y-3">
              <h2 className="text-sm font-semibold">Offline Eval Comparison Runs (Accuracy · Latency · Cost ₹)</h2>
              {(evalsQ.data?.eval_runs ?? []).map((run) => (
                <div key={run.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold">{run.dataset_name} ({run.prompt_name})</span>
                    <Badge variant={run.status === "completed" ? "success" : "warning"}>{run.status}</Badge>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2 font-mono">
                    {(run.summary_json?.comparisons ?? []).map((c, idx) => (
                      <div key={idx} className="p-2 rounded border border-slate-800">
                        v{c.version} · {c.model} → acc: {c.accuracy ?? 0} | p95: {c.p95_latency_ms ?? 0}ms | ₹{c.total_cost_inr ?? 0}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </Card>
          </section>
        )}

        {activeTab === "traces" && (
          <Card className="p-4 space-y-3">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h2 className="text-sm font-semibold">OpenSearch Trace Inspector (PII Scrubbed)</h2>
              <select
                className="rounded-lg bg-slate-950 border border-slate-800 px-3 py-1.5 text-xs"
                value={selectedTeamFilter}
                onChange={(e) => setSelectedTeamFilter(e.target.value)}
              >
                <option value="all">All Teams</option>
                {(teamsQ.data?.teams ?? []).map((tm) => (
                  <option key={tm.id} value={tm.id}>{tm.name}</option>
                ))}
              </select>
            </div>
            <div className="overflow-x-auto text-xs font-mono">
              <table className="w-full text-left">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2">Provider / Model</th>
                    <th>Cache</th>
                    <th>Fallback</th>
                    <th>Latency</th>
                    <th>Cost ₹</th>
                    <th>Redacted Prompt</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredTraces.map((tr) => (
                    <tr key={tr.trace_id} className="border-b border-slate-800/60">
                      <td className="py-2">{tr.provider} / {tr.model}</td>
                      <td>{tr.cache_hit ? <Badge variant="success">HIT</Badge> : "MISS"}</td>
                      <td>{tr.fallback_used ? <Badge variant="warning">YES</Badge> : "no"}</td>
                      <td>{tr.latency_ms} ms</td>
                      <td>₹{tr.cost_inr}</td>
                      <td>{sanitizeDisplayText(tr.redacted_prompt, 80)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}

        {activeTab === "orders" && (
          <Card className="p-4 space-y-3">
            <h2 className="text-sm font-semibold">Mock Orders Database (M8 Refund Agent State)</h2>
            <div className="overflow-x-auto text-xs font-mono">
              <table className="w-full text-left">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2">Code</th>
                    <th>Customer</th>
                    <th>Tier</th>
                    <th>Amount ₹</th>
                    <th>Delay</th>
                    <th>Order Status</th>
                    <th>Refund Status</th>
                  </tr>
                </thead>
                <tbody>
                  {(ordersQ.data?.orders ?? []).map((o) => (
                    <tr key={o.id} className="border-b border-slate-800/60">
                      <td className="py-2">{o.order_code}</td>
                      <td>{sanitizeDisplayText(o.customer_name)}</td>
                      <td><Badge>{o.customer_tier}</Badge></td>
                      <td>₹{o.amount_inr}</td>
                      <td>{o.delivery_delay_mins}m</td>
                      <td>{o.order_status}</td>
                      <td><Badge variant={o.refund_status === "approved" ? "success" : "default"}>{o.refund_status}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}

