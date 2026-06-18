import { notFetch } from "./client";
import type { Alert } from "@/types";

export const getAlerts = (limit = 50) =>
  notFetch<Alert[]>(`/alerts?limit=${limit}`);

export const acknowledgeAlert = (alertId: string) =>
  notFetch<Alert>(`/alerts/${alertId}/ack`, { method: "POST" });

export const sendTestAlert = () =>
  notFetch<{ message: string }>("/alerts/test", { method: "POST" });
