import { cn } from "@/lib/utils";
import type { RiskClass } from "@/types";

const config: Record<RiskClass, { label: string; classes: string }> = {
  1: { label: "Bajo",    classes: "bg-alert-verde    border-alert-verde    alert-verde"    },
  2: { label: "Medio",   classes: "bg-alert-amarillo border-alert-amarillo alert-amarillo" },
  3: { label: "Alto",    classes: "bg-alert-rojo     border-alert-rojo     alert-rojo"     },
  4: { label: "Crítico", classes: "bg-alert-critico  border-alert-critico  alert-critico"  },
};

export function RiskBadge({ zoneClass, className }: { zoneClass: RiskClass; className?: string }) {
  const { label, classes } = config[zoneClass];
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold",
        classes,
        className
      )}
    >
      {label}
    </span>
  );
}
