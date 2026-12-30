/**
 * [ZONE: frontend | LAYER: app] frontend/app/page.tsx
 * Role: Root Next.js page entry point rendering the Tomato AI Admin Control Plane.
 * Pre-Flow (Upstream): frontend/app/layout.tsx.
 * Functional Flow (This File): Renders AdminDashboard from frontend/logic/AdminDashboard.tsx.
 * Post-Flow (Downstream): AdminDashboard tabs consuming useTomatoHooks.ts -> /api/bff/*.
 */
import { AdminDashboard } from "../logic/AdminDashboard";

export default function HomePage() {
  return <AdminDashboard />;
}

