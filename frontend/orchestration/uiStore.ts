/**
 * [ZONE: frontend | LAYER: orchestration] frontend/orchestration/uiStore.ts
 * Role: Zustand store for client-side UI navigation, team filter, and polling interval state.
 * Pre-Flow (Upstream): User interactions in frontend/logic/AdminDashboard.tsx.
 * Functional Flow (This File): Tracks activeTab, selectedTeamFilter, and autoRefreshMs in memory.
 * Post-Flow (Downstream): Drives query polling/filtering in useTomatoHooks.ts and tab rendering in AdminDashboard.tsx.
 */
import { create } from "zustand";

export type ActiveTab = "overview" | "teams" | "prompts" | "traces" | "orders";

interface UiStoreState {
  activeTab: ActiveTab;
  selectedTeamFilter: string;
  autoRefreshMs: number;
  setActiveTab: (tab: ActiveTab) => void;
  setSelectedTeamFilter: (teamId: string) => void;
  setAutoRefreshMs: (ms: number) => void;
}

export const useUiStore = create<UiStoreState>((set) => ({
  activeTab: "overview",
  selectedTeamFilter: "all",
  autoRefreshMs: 5000,
  setActiveTab: (activeTab) => set({ activeTab }),
  setSelectedTeamFilter: (selectedTeamFilter) => set({ selectedTeamFilter }),
  setAutoRefreshMs: (autoRefreshMs) => set({ autoRefreshMs }),
}));

