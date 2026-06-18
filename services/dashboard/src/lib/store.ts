"use client";
import { create } from "zustand";

interface AppState {
  selectedZoneId: number | null;
  nlDockOpen: boolean;
  setSelectedZone: (id: number | null) => void;
  setNlDockOpen: (open: boolean) => void;
}

export const useAppStore = create<AppState>((set) => ({
  selectedZoneId: null,
  nlDockOpen: false,
  setSelectedZone: (id) => set({ selectedZoneId: id }),
  setNlDockOpen: (open) => set({ nlDockOpen: open }),
}));
