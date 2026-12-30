/**
 * [ZONE: frontend | LAYER: config] frontend/next.config.ts
 * Role: Next.js server-side BFF rewrite proxy and security response headers.
 * Pre-Flow (Upstream): Browser requests to /api/bff/* and page routes.
 * Functional Flow (This File): Rewrites /api/bff/:path* server-side to BFF_INTERNAL_URL and enforces nosniff, DENY, and Referrer-Policy headers.
 * Post-Flow (Downstream): gateway_services/bff_zod_barrier (:3001 / Cloud Run BFF).
 */
import type { NextConfig } from "next";

const BFF_INTERNAL_URL = process.env.BFF_INTERNAL_URL;

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    if (!BFF_INTERNAL_URL) return [];
    return [
      {
        source: "/api/bff/:path*",
        destination: `${BFF_INTERNAL_URL}/api/bff/:path*`,
      },
    ];
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
    ];
  },
};

export default nextConfig;
