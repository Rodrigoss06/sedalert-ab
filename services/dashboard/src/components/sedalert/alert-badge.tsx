import { cn } from "@/lib/utils";
import type { AlertLevel } from "@/types";

const config: Record<AlertLevel, { icon: string; classes: string }> = {
  VERDE:    { icon: "🟢", classes: "bg-alert-verde    border-alert-verde    alert-verde"    },
  AMARILLO: { icon: "🟡", classes: "bg-alert-amarillo border-alert-amarillo alert-amarillo" },
  ROJO:     { icon: "🔴", classes: "bg-alert-rojo     border-alert-rojo     alert-rojo"     },
};

export function AlertBadge({
  level,
  showLabel = true,
  className,
}: {
  level: AlertLevel;
  showLabel?: boolean;
  className?: string;
}) {
  const { icon, classes } = config[level];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold",
        classes,
        className
      )}
    >
      <span>{icon}</span>
      {showLabel && <span>{level}</span>}
    </span>
  );
}
