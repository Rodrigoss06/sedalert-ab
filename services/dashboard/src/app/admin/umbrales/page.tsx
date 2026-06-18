"use client";
import { Sliders } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

const THRESHOLDS = [
  { variable: "Turbidez",         unit: "NTU",   amarillo: 100, rojo: 200, note: "RN-01/02" },
  { variable: "Nivel de agua",    unit: "m",     amarillo: 9.0, rojo: 10.5, note: "RN-01" },
  { variable: "Precipitación",    unit: "mm/h",  amarillo: 15,  rojo: 30, note: "RN-01" },
  { variable: "Caudal",          unit: "m³/s",  amarillo: 8.0, rojo: 12.0, note: "RN-01" },
  { variable: "RUSLE",            unit: "t/ha/año", amarillo: 50, rojo: 200, note: "RN-08" },
  { variable: "Carga sedimentos", unit: "t/ha/d", amarillo: 0.015, rojo: 0.027, note: "RN-08" },
];

export default function UmbralesAdmin() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <Sliders className="h-6 w-6 text-primary" />
          Configuración de Umbrales
        </h1>
        <p className="text-sm text-muted-foreground">RF-17 · Umbrales por variable y punto de monitoreo</p>
      </div>
      <p className="text-xs text-muted-foreground bg-muted rounded-md px-3 py-2">
        Los cambios en esta pantalla modificarán los umbrales de alerta del motor de notificaciones.
        Funcionalidad de guardado disponible en la siguiente iteración.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {THRESHOLDS.map((t) => (
          <Card key={t.variable}>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">
                {t.variable}
                <span className="ml-2 text-xs text-muted-foreground font-normal">{t.note}</span>
              </CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3">
              <div>
                <p className="text-xs text-muted-foreground mb-1">🟡 AMARILLO ({t.unit})</p>
                <Input defaultValue={t.amarillo} type="number" className="h-8 text-xs" disabled />
              </div>
              <div>
                <p className="text-xs text-muted-foreground mb-1">🔴 ROJO ({t.unit})</p>
                <Input defaultValue={t.rojo} type="number" className="h-8 text-xs" disabled />
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
