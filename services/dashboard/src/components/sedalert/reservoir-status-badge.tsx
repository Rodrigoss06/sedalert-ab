import { Droplets } from "lucide-react";
import { cn } from "@/lib/utils";
import type { AlertLevel } from "@/types";

interface ReservoirStatusBadgeProps {
  pct: number;
  alertLevel: AlertLevel;
  className?: string;
}

const levelConfig: Record<AlertLevel, { classes: string; label: string }> = {
  VERDE:    { classes: "bg-alert-verde    border-alert-verde    alert-verde",    label: "Normal" },
  AMARILLO: { classes: "bg-alert-amarillo border-alert-amarillo alert-amarillo", label: "Vigilancia" },
  ROJO:     { classes: "bg-alert-rojo     border-alert-rojo     alert-rojo",     label: "Crítico" },
};

export function ReservoirStatusBadge({ pct, alertLevel, className }: ReservoirStatusBadgeProps) {
  const { classes, label } = levelConfig[alertLevel];
  return (
    <div
      className={cn(
        "inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-sm font-semibold",
        classes,
        className
      )}
    >
      <Droplets className="h-4 w-4" />
      <span>Embalse {pct.toFixed(0)}%</span>
      <span className="opacity-70 text-xs font-normal">· {label}</span>
    </div>
  );
}
