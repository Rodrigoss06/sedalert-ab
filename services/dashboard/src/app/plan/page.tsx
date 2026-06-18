import Link from "next/link";
import { Target, ArrowRight } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { RiskBadge } from "@/components/sedalert/risk-badge";
import type { RiskClass } from "@/types";

const HIGH_RISK_ZONES = [
  { id: 3, name: "Imata Oeste",  zoneClass: 3 as RiskClass, rusle: 187.3, dominant: "Cobertura degradada" },
  { id: 5, name: "Bocatoma",    zoneClass: 3 as RiskClass, rusle: 142.7, dominant: "Velocidad de flujo" },
];

export default function PlanIndex() {
  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold">Plan de Acción</h1>
        <p className="text-sm text-muted-foreground">
          Zonas con riesgo Alto o Crítico — Fichas de Decisión activas (RF-20)
        </p>
      </div>

      <div className="space-y-4">
        {HIGH_RISK_ZONES.map((z) => (
          <Card key={z.id} className="border-secondary/30">
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-3">
                  <Target className="h-5 w-5 text-secondary" />
                  {z.name}
                </CardTitle>
                <RiskBadge zoneClass={z.zoneClass} />
              </div>
            </CardHeader>
            <CardContent className="flex items-center justify-between">
              <div className="text-sm text-muted-foreground space-y-1">
                <p>RUSLE: <span className="font-medium text-foreground">{z.rusle} t/ha/año</span></p>
                <p>Causa dominante: <span className="font-medium text-foreground">{z.dominant}</span></p>
              </div>
              <Link
                href={`/plan/${z.id}`}
                className="inline-flex items-center gap-2 rounded-lg bg-primary px-3 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/80 transition-colors"
              >
                Ver Ficha <ArrowRight className="h-4 w-4" />
              </Link>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
