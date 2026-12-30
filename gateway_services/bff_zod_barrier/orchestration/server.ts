/**
 * [ZONE: gateway_services | LAYER: orchestration] gateway_services/bff_zod_barrier/orchestration/server.ts
 * Role: Hono BFF HTTP server (:3001) isolating frontend from backend Control Plane.
 * Pre-Flow (Upstream): Next.js /api/bff/* proxy (frontend) or edge_nginx (:80).
 * Functional Flow (This File): Applies enforceCors, runs Zod schema validation (schemas.ts), proxies validated payloads via forwardToControlPlane, and sanitizes errors.
 * Post-Flow (Downstream): controlPlaneClient.ts -> backend/control_plane (:8001), returning sanitized JSON to frontend.
 */
import { serve } from "@hono/node-server";
import { Hono } from "hono";
import type { ZodTypeAny } from "zod";
import { forwardToControlPlane } from "../integration/controlPlaneClient.js";
import {
  ApiKeyCreateInputSchema,
  EvalTriggerInputSchema,
  PromptCreateInputSchema,
  TeamCreateInputSchema,
  TeamUpdateInputSchema,
} from "../logic/schemas.js";
import { enforceCors, sanitizeOutboundError } from "../security/barrier.js";

const app = new Hono();
app.use("*", enforceCors);

async function proxyValidated(
  path: string,
  method: "GET" | "POST" | "PATCH" | "DELETE",
  rawBody?: unknown,
  schema?: ZodTypeAny
) {
  let validated = rawBody;
  if (schema) {
    const parsed = schema.safeParse(rawBody);
    if (!parsed.success) {
      return { status: 400 as const, body: { error: "Zod validation failed", issues: parsed.error.issues } };
    }
    validated = parsed.data;
  }
  const upstream = await forwardToControlPlane(path, method, validated);
  if (upstream.status >= 400) {
    return { status: upstream.status as 400 | 403 | 404 | 500, body: sanitizeOutboundError(upstream.status) };
  }
  return { status: upstream.status as 200 | 201, body: upstream.data };
}

app.get("/api/bff/healthz", (c) => c.json({ status: "ok" }));

app.get("/api/bff/teams", async (c) => {
  const res = await proxyValidated("/internal/teams", "GET");
  return c.json(res.body, res.status);
});

app.post("/api/bff/teams", async (c) => {
  const raw = await c.req.json().catch(() => null);
  const res = await proxyValidated("/internal/teams", "POST", raw, TeamCreateInputSchema);
  return c.json(res.body, res.status);
});

app.patch("/api/bff/teams/:teamId", async (c) => {
  const raw = await c.req.json().catch(() => null);
  const res = await proxyValidated(`/internal/teams/${c.req.param("teamId")}`, "PATCH", raw, TeamUpdateInputSchema);
  return c.json(res.body, res.status);
});

app.get("/api/bff/keys", async (c) => {
  const teamId = c.req.query("team_id");
  const qs = teamId ? `?team_id=${encodeURIComponent(teamId)}` : "";
  const res = await proxyValidated(`/internal/keys${qs}`, "GET");
  return c.json(res.body, res.status);
});

app.post("/api/bff/keys", async (c) => {
  const raw = await c.req.json().catch(() => null);
  const res = await proxyValidated("/internal/keys", "POST", raw, ApiKeyCreateInputSchema);
  return c.json(res.body, res.status);
});

app.delete("/api/bff/keys/:keyId", async (c) => {
  const res = await proxyValidated(`/internal/keys/${c.req.param("keyId")}`, "DELETE");
  return c.json(res.body, res.status);
});

app.get("/api/bff/prompts", async (c) => {
  const res = await proxyValidated("/internal/prompts", "GET");
  return c.json(res.body, res.status);
});

app.post("/api/bff/prompts", async (c) => {
  const raw = await c.req.json().catch(() => null);
  const res = await proxyValidated("/internal/prompts", "POST", raw, PromptCreateInputSchema);
  return c.json(res.body, res.status);
});

app.post("/api/bff/prompts/:name/promote/:version", async (c) => {
  const { name, version } = c.req.param();
  const res = await proxyValidated(`/internal/prompts/${encodeURIComponent(name)}/promote/${encodeURIComponent(version)}`, "POST");
  return c.json(res.body, res.status);
});

app.get("/api/bff/evals", async (c) => {
  const res = await proxyValidated("/internal/evals", "GET");
  return c.json(res.body, res.status);
});

app.post("/api/bff/evals", async (c) => {
  const raw = await c.req.json().catch(() => null);
  const res = await proxyValidated("/internal/evals", "POST", raw, EvalTriggerInputSchema);
  return c.json(res.body, res.status);
});

app.get("/api/bff/metrics/overview", async (c) => {
  const res = await proxyValidated("/internal/metrics/overview", "GET");
  return c.json(res.body, res.status);
});

app.get("/api/bff/metrics/experiments", async (c) => {
  const res = await proxyValidated("/internal/metrics/experiments", "GET");
  return c.json(res.body, res.status);
});

app.get("/api/bff/traces", async (c) => {
  const res = await proxyValidated("/internal/traces", "GET");
  return c.json(res.body, res.status);
});

app.get("/api/bff/orders", async (c) => {
  const res = await proxyValidated("/internal/orders", "GET");
  return c.json(res.body, res.status);
});

const port = Number(process.env.PORT ?? 3001);
serve({ fetch: app.fetch, port });
export default app;

