/**
 * [ZONE: frontend | LAYER: app] frontend/app/layout.tsx
 * Role: Next.js RootLayout wrapping the Admin UI with global styles and QueryClient Providers.
 * Pre-Flow (Upstream): Browser requests to / served by Next.js or edge_nginx (:80).
 * Functional Flow (This File): Loads globals.css and mounts orchestration/Providers.tsx around page children.
 * Post-Flow (Downstream): frontend/app/page.tsx -> frontend/logic/AdminDashboard.tsx.
 */
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Providers } from "../orchestration/Providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "Tomato AI Platform — Admin Control Plane",
  description: "Internal LLM Gateway & LLMOps Control Plane",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}

