---
name: frontend-ui-boundary
description: Rules for building the Next.js / React Admin UI strictly isolated from backend services.
---
# Frontend UI Rules
1. **Strict TypeScript React Only:** All components and modules must use `.tsx` / `.ts` (`allowJs: false`, `strict: true` in `tsconfig.json`). Do not create `.js` or `.jsx` source files.
2. **UI & State Stack:** Use **shadcn/ui** (Tailwind CSS + Radix/Lucide primitives) for components, **TanStack Query (`@tanstack/react-query`)** for server state fetched from `/api/bff/*`, and **Zustand** strictly for lightweight client UI state (selected team filter, time window, drawers).
3. Place UI pages/components in `logic/`, typed `/api/bff/*` fetchers & TanStack Query hooks in `integration/`, Next.js layout/routing & Zustand stores in `orchestration/`, CSP/sanitization in `security/`, and render tests in `harness/`.
4. NEVER import Python/backend modules, database clients, or secrets (`INTERNAL_ADMIN_TOKEN`, LLM API keys).
5. All data fetches must call `/api/bff/*` (handled by `gateway_services/bff_zod_barrier`).

