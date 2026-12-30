/**
 * [ZONE: gateway_services | LAYER: security] gateway_services/bff_zod_barrier/security/barrier.ts
 * Role: CORS origin allow-list enforcement and outbound error sanitization barrier.
 * Pre-Flow (Upstream): HTTP requests entering bff_zod_barrier/orchestration/server.ts from Next.js / browser.
 * Functional Flow (This File): Rejects unapproved origins (403), sets CORS headers, and maps raw backend 4xx/5xx errors to safe generic messages.
 * Post-Flow (Downstream): Hono route handlers in server.ts and sanitized JSON responses back to frontend.
 */
import type { Context, Next } from "hono";

const ALLOWED_ORIGINS = new Set(
  (process.env.ALLOWED_ORIGINS ?? "http://localhost,http://localhost:3000").split(",").map((s) => s.trim())
);

export async function enforceCors(c: Context, next: Next): Promise<Response | void> {
  const origin = c.req.header("Origin");
  if (origin && !ALLOWED_ORIGINS.has(origin)) {
    return c.json({ error: "CORS origin rejected by BFF barrier" }, 403);
  }
  if (origin) {
    c.header("Access-Control-Allow-Origin", origin);
    c.header("Access-Control-Allow-Methods", "GET,POST,PATCH,DELETE,OPTIONS");
    c.header("Access-Control-Allow-Headers", "Content-Type,Authorization");
    c.header("Vary", "Origin");
  }
  if (c.req.method === "OPTIONS") {
    return c.body(null, 204);
  }
  await next();
}

export function sanitizeOutboundError(statusCode: number): { error: string } {
  if (statusCode === 404) return { error: "Resource not found" };
  if (statusCode === 400 || statusCode === 422) return { error: "Invalid request payload" };
  return { error: "Backend operation failed safely" };
}

