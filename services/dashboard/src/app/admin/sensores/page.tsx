"use client";
import { Activity } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { AlertBadge } from "@/components/sedalert/alert-badge";
import { useReadings, useHealth } from "@/lib/hooks/use-readings";
import { format } from "date-fns";
import { es } from "date-fns/locale";

const SENSOR_LABELS: Record<string, string> = {
  turbidity:   "Turbidez (NTU)",
  water_level: "Nivel de agua (m)",
  rainfall:    "Precipitación (mm/h)",
  flow:        "Caudal (m³/s)",
};

export default function SensoresAdmin() {
  const { data: readings, isLoading } = useReadings(40);
  const { data: health } = useHealth();

  const byDevice = new Map<string, typeof readings>();
  (readings ?? []).forEach((r) => {
    const arr = byDevice.get(r.device_id) ?? [];
    arr.push(r);
    byDevice.set(r.device_id, arr);
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <Activity className="h-6 w-6 text-primary" />
            Estado de Sensores
          </h1>
          <p className="text-sm text-muted-foreground">Nodos IoT LoRaWAN · Lecturas cada 15 min (RN-04: 5 min en alerta ROJA)</p>
        </div>
        <div className="text-xs text-muted-foreground text-right">
          {health && (
            <>
              <p>DB: <Badge variant={health.db === "connected" ? "default" : "destructive"} className="text-[10px]">{health.db}</Badge></p>
              <p className="mt-1">{health.readings_last_hour} lecturas/h</p>
            </>
          )}
        </div>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-40" />)}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from(byDevice.entries()).map(([deviceId, rList]) => {
            const latest = rList?.[0];
            return (
              <Card key={deviceId}>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm flex items-center justify-between">
                    <span className="font-mono text-xs">{deviceId}</span>
                    {latest && <AlertBadge level={latest.alert_level} showLabel={false} />}
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2">
                  {rList?.slice(0, 3).map((r) => (
                    <div key={r.reading_id} className="flex items-center justify-between text-xs">
                      <span className="text-muted-foreground">{SENSOR_LABELS[r.sensor_type] ?? r.sensor_type}</span>
                      <span className="font-medium">
                        {parseFloat(String(r.measured_value)).toFixed(1)} {r.unit}
                      </span>
                    </div>
                  ))}
                  {latest && (
                    <p className="text-[10px] text-muted-foreground pt-1 border-t border-border">
                      Última lectura: {format(new Date(latest.recorded_at), "dd/MM HH:mm:ss", { locale: es })}
                    </p>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
