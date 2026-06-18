"use client";
import { useQuery } from "@tanstack/react-query";
import { getReadings, getHealth } from "@/lib/api/ml-engine";

export function useReadings(limit = 20) {
  return useQuery({
    queryKey: ["readings", limit],
    queryFn: () => getReadings(limit),
    refetchInterval: 30_000,
    staleTime: 20_000,
  });
}

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    refetchInterval: 30_000,
    staleTime: 20_000,
  });
}
