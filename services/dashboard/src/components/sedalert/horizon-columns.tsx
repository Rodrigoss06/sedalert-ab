import { Clock, CalendarDays, Globe2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ValidationSeal } from "./validation-seal";
import type { ScoredAlternative } from "@/types";

interface HorizonColumnsProps {
  alternatives: ScoredAlternative[];
}

const horizons = [
  {
    key: "inmediato" as const,
    label: "Inmediato",
    sub: "Días – semanas",
    icon: Clock,
    color: "text-alert-rojo",
    border: "border-alert-rojo",
    description: "Respuesta a alerta activa, acciones operativas",
  },
  {
    key: "ventana_seca" as const,
    label: "Ventana Seca",
    sub: "Abril – Noviembre",
    icon: CalendarDays,
    color: "text-alert-amarillo",
    border: "border-alert-amarillo",
    description: "Obras estructurales preventivas",
  },
  {
    key: "cuenca" as const,
    label: "Cuenca",
    sub: "Años",
    icon: Globe2,
    color: "text-primary",
    border: "border-primary",
    description: "Estrategia integral de gobernanza",
  },
] as const;

export function HorizonColumns({ alternatives }: HorizonColumnsProps) {
  return (
    <div className="space-y-3">
      <ValidationSeal />
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {horizons.map(({ key, label, sub, icon: Icon, color, border, description }) => {
          const items = alternatives.filter((a) => a.horizon === key);
          return (
            <Card key={key} className={`border-l-4 ${border}`}>
              <CardHeader className="pb-2 pt-4">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Icon className={`h-4 w-4 ${color}`} />
                  <span className={color}>{label}</span>
                  <span className="text-xs text-muted-foreground font-normal">({sub})</span>
                </CardTitle>
                <p className="text-xs text-muted-foreground">{description}</p>
              </CardHeader>
              <CardContent className="pb-4">
                {items.length === 0 ? (
                  <p className="text-xs text-muted-foreground italic">Sin acciones para este horizonte</p>
                ) : (
                  <ul className="space-y-2">
                    {items.map((alt, i) => (
                      <li key={alt.solution.solution_id} className="flex items-start gap-2 text-xs">
                        <span className="text-muted-foreground shrink-0">{i + 1}.</span>
                        <div>
                          <span className="font-medium">{alt.solution.name}</span>
                          <span className="text-muted-foreground ml-1">· score {alt.score}</span>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
