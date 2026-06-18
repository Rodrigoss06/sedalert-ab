"use client";
import { useMutation } from "@tanstack/react-query";
import { nlQuery } from "@/lib/api/ml-engine";

export function useNLQuery() {
  return useMutation({
    mutationFn: ({ question, subbasinId }: { question: string; subbasinId?: number }) =>
      nlQuery(question, subbasinId),
  });
}
