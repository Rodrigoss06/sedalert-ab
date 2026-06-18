"use client";
import { useQuery } from "@tanstack/react-query";
import { getForecast, getKpisNivel1, getKpisNivel2 } from "@/lib/api/ml-engine";

export function useForecast(subbasinId: number, horizonDays: number) {
  return useQuery({
    queryKey: ["forecast", subbasinId, horizonDays],
    queryFn: () => getForecast(subbasinId, horizonDays),
    refetchInterval: 300_000,
    staleTime: 240_000,
  });
}

export function useKpisNivel1() {
  return useQuery({
    queryKey: ["kpis", "nivel1"],
    queryFn: getKpisNivel1,
    refetchInterval: 60_000,
    staleTime: 50_000,
  });
}

export function useKpisNivel2() {
  return useQuery({
    queryKey: ["kpis", "nivel2"],
    queryFn: getKpisNivel2,
    refetchInterval: 300_000,
    staleTime: 240_000,
  });
}
