import { mlFetch } from "./client";
import type { SensorReading, ForecastResponse, HealthStatus, KpiNivel1, KpiNivel2 } from "@/types";

export const getHealth = () => mlFetch<HealthStatus>("/health");

export const getReadings = (limit = 20) =>
  mlFetch<SensorReading[]>(`/readings?limit=${limit}`);

export const getForecast = (subbasinId: number, horizonDays: number) =>
  mlFetch<ForecastResponse>("/forecast/sediment", {
    method: "POST",
    body: JSON.stringify({ subbasin_id: subbasinId, horizon_days: horizonDays }),
  });

export const getKpisNivel1 = () => mlFetch<KpiNivel1>("/kpis/nivel1");
export const getKpisNivel2 = () => mlFetch<KpiNivel2>("/kpis/nivel2");

export const nlQuery = (question: string, subbasinId?: number) =>
  mlFetch<{ answer: string; intent: string; data?: unknown }>("/nl/query", {
    method: "POST",
    body: JSON.stringify({ question, subbasin_id: subbasinId }),
  });
