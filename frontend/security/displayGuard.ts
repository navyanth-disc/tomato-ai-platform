/**
 * [ZONE: frontend | LAYER: security] frontend/security/displayGuard.ts
 * Role: Frontend XSS/display security helpers — never store secrets or render raw HTML.
 * Pre-Flow (Upstream): Untrusted strings and key prefixes from BFF responses in AdminDashboard.tsx.
 * Functional Flow (This File): Masks API key prefixes and strips angle brackets / truncates display strings.
 * Post-Flow (Downstream): Safe text rendered in AdminDashboard.tsx UI.
 */

export function maskSecretPrefix(prefix: string): string {
  const clean = prefix.replace(/[^a-zA-Z0-9_\-]/g, "");
  return `${clean.slice(0, 12)}••••••••`;
}

export function sanitizeDisplayText(input: unknown, maxLen = 200): string {
  if (typeof input !== "string") return "";
  return input.replace(/[<>]/g, "").slice(0, maxLen);
}

