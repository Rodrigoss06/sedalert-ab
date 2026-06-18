import { recFetch } from "./client";
import type { DecisionSheet, Solution, Intervention, RiskClass } from "@/types";

export const getDecisionSheets = (subbasinId?: number) => {
  const qs = subbasinId ? `?subbasin_id=${subbasinId}` : "";
  return recFetch<DecisionSheet[]>(`/decision-sheets${qs}`);
};

export const getDecisionSheet = (sheetId: string) =>
  recFetch<DecisionSheet>(`/decision-sheets/${sheetId}`);

export const classifyZone = (subbasinId: number) =>
  recFetch<{ zone_class: RiskClass; score: number; dominant_cause: string }>(
    `/classify/zone`,
    { method: "POST", body: JSON.stringify({ subbasin_id: subbasinId }) }
  );

export const getSolutions = () =>
  recFetch<Solution[]>("/catalog/solutions");

export const getInterventions = () =>
  recFetch<Intervention[]>("/interventions");

export const registerIntervention = (data: Omit<Intervention, "intervention_id" | "effectiveness_pct">) =>
  recFetch<Intervention>("/interventions/register", {
    method: "POST",
    body: JSON.stringify(data),
  });
