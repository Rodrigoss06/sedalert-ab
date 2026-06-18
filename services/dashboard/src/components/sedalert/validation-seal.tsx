import { AlertTriangle } from "lucide-react";
import { cn } from "@/lib/utils";

export function ValidationSeal({ compact = false, className }: { compact?: boolean; className?: string }) {
  if (compact) {
    return (
      <span
        className={cn(
          "inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs font-medium",
          "bg-alert-amarillo border-alert-amarillo alert-amarillo",
          className
        )}
      >
        <AlertTriangle className="h-3 w-3" />
        alternativa potencial sujeta a evaluación técnica
      </span>
    );
  }
  return (
    <div
      className={cn(
        "flex items-start gap-2 rounded-md border p-3",
        "bg-alert-amarillo border-alert-amarillo",
        className
      )}
    >
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 alert-amarillo" />
      <p className="text-sm font-medium alert-amarillo">
        alternativa potencial sujeta a evaluación técnica (RN-19) — las recomendaciones de este sistema
        son criterios técnicos sustentados; la decisión final corresponde al operador o equipo experto.
      </p>
    </div>
  );
}
