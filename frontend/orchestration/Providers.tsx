/**
 * [ZONE: frontend | LAYER: orchestration] frontend/orchestration/Providers.tsx
 * Role: Client-side TanStack QueryClientProvider wrapper for React state hydration.
 * Pre-Flow (Upstream): frontend/app/layout.tsx.
 * Functional Flow (This File): Instantiates a singleton QueryClient and provides it to all child components.
 * Post-Flow (Downstream): Enables useQuery/useMutation in frontend/integration/useTomatoHooks.ts.
 */
"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(() => new QueryClient());
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}

