import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Info, TrendingUp, TrendingDown } from "lucide-react";
import { cn } from "@/lib/utils";

type KpiVariant = "operativo" | "estrategico";
type KpiTipo = "medido" | "proyectado" | "estatico";

interface KpiCardProps {
  titulo: string;
  valor: string;
  unidad?: string;
  delta?: string;
  deltaPositive?: boolean;
  formula?: string;
  fuente?: string;
  tipo?: KpiTipo;
  variant?: KpiVariant;
  className?: string;
}

const tipoConfig: Record<KpiTipo, { label: string; classes: string }> = {
  medido:     { label: "MEDIDO",     classes: "bg-blue-500/10 text-blue-400 border-blue-500/30" },
  proyectado: { label: "PROYECTADO", classes: "bg-violet-500/10 text-violet-400 border-violet-500/30" },
  estatico:   { label: "ESTÁTICO",   classes: "bg-muted text-muted-foreground border-border" },
};

export function KpiCard({
  titulo,
  valor,
  unidad,
  delta,
  deltaPositive = true,
  formula,
  fuente,
  tipo = "medido",
  variant = "operativo",
  className,
}: KpiCardProps) {
  const { label, classes } = tipoConfig[tipo];
  const isEstrategico = variant === "estrategico";

  return (
    <Card className={cn("h-full", isEstrategico && "border-primary/20", className)}>
      <CardContent className="p-5">
        <div className="flex items-start justify-between gap-2 mb-1">
          <p className="text-xs text-muted-foreground leading-tight">{titulo}</p>
          <div className="flex items-center gap-1 shrink-0">
            <Badge variant="outline" className={cn("text-[10px] px-1.5 py-0 h-4", classes)}>
              {label}
            </Badge>
            {(formula || fuente) && (
              <Tooltip>
                <TooltipTrigger className="inline-flex cursor-help">
                  <Info className="h-3 w-3 text-muted-foreground" />
                </TooltipTrigger>
                <TooltipContent className="max-w-xs text-xs">
                  {formula && <p className="font-medium mb-1">{formula}</p>}
                  {fuente && <p className="text-muted-foreground">Fuente: {fuente}</p>}
                </TooltipContent>
              </Tooltip>
            )}
          </div>
        </div>

        <div className="flex items-baseline gap-1">
          <span className={cn("font-bold leading-none", isEstrategico ? "text-3xl" : "text-2xl")}>
            {valor}
          </span>
          {unidad && <span className="text-xs text-muted-foreground">{unidad}</span>}
        </div>

        {delta && (
          <div className={cn("mt-1 flex items-center gap-0.5 text-xs", deltaPositive ? "text-alert-verde" : "text-alert-rojo")}>
            {deltaPositive ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}
            <span>{delta}</span>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
