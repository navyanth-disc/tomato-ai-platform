/**
 * [ZONE: frontend | LAYER: config] frontend/tailwind.config.ts
 * Role: Tailwind CSS content scan configuration across app, logic, and orchestration layers.
 * Pre-Flow (Upstream): Next.js / PostCSS build pipeline.
 * Functional Flow (This File): Configures utility class scanning for ./app, ./logic, and ./orchestration.
 * Post-Flow (Downstream): Compiled CSS bundle served by frontend.
 */
import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./logic/**/*.{ts,tsx}", "./orchestration/**/*.{ts,tsx}"],
  theme: {
    extend: {},
  },
  plugins: [],
};

export default config;

