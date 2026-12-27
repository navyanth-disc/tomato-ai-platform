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

