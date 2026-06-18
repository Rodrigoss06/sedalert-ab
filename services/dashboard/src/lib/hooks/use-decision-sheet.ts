"use client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { getDecisionSheets, getDecisionSheet, classifyZone, registerIntervention, getSolutions, getInterventions } from "@/lib/api/recommendation";
import type { Intervention } from "@/types";

export function useDecisionSheets(subbasinId?: number) {
  return useQuery({
    queryKey: ["decision-sheets", subbasinId],
    queryFn: () => getDecisionSheets(subbasinId),
    staleTime: 60_000,
  });
}

export function useDecisionSheet(sheetId: string) {
  return useQuery({
    queryKey: ["decision-sheet", sheetId],
    queryFn: () => getDecisionSheet(sheetId),
    staleTime: 60_000,
  });
}

export function useClassifyZone() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: classifyZone,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["decision-sheets"] }),
  });
}

export function useSolutions() {
  return useQuery({
    queryKey: ["solutions"],
    queryFn: getSolutions,
    staleTime: 300_000,
  });
}

export function useInterventions() {
  return useQuery({
    queryKey: ["interventions"],
    queryFn: getInterventions,
    staleTime: 60_000,
  });
}

export function useRegisterIntervention() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: Omit<Intervention, "intervention_id" | "effectiveness_pct">) =>
      registerIntervention(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["interventions"] });
      qc.invalidateQueries({ queryKey: ["decision-sheets"] });
    },
  });
}
