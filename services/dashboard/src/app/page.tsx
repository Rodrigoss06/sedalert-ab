"use client";
import { useMemo } from "react";
import Link from "next/link";
import { ArrowRight, Bell, Zap, Waves, CloudRain } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { KpiCard } from "@/components/sedalert/kpi-card";
import { AlertBadge } from "@/components/sedalert/alert-badge";
import { TimeseriesChart } from "@/components/sedalert/timeseries-chart";
import { MapWidget } from "@/components/sedalert/map-widget";
import { useReadings } from "@/lib/hooks/use-readings";
import { useAlerts } from "@/lib/hooks/use-alerts";
import { useForecast, useKpisNivel1 } from "@/lib/hooks/use-forecast";
import { useAppStore } from "@/lib/store";
import type { AlertLevel, SensorReading } from "@/types";
import { format } from "date-fns";
import { es } from "date-fns/locale";

/* Demo zone data until real GIS layer is available */
const DEMO_ZONES = [
  { subbasin_id: 1, name: "Sumbay", zone_class: 2 as const, rusle_tha_year: 28.4, lat: -15.62, lng: -71.05 },
  { subbasin_id: 2, name: "Pillones", zone_class: 2 as const, rusle_tha_year: 34.1, lat: -15.75, lng: -71.10 },
  { subbasin_id: 3, name: "Imata Oeste", zone_class: 3 as const, rusle_tha_year: 187.3, lat: -15.85, lng: -70.85 },
  { subbasin_id: 4, name: "Pañe Norte", zone_class: 1 as const, rusle_tha_year: 8.2, lat: -15.50, lng: -70.95 },
  { subbasin_id: 5, name: "Bocatoma", zone_class: 3 as const, rusle_tha_year: 142.7, lat: -15.92, lng: -71.20 },
];

function globalLevel(readings: SensorReading[]): AlertLevel {
  const order: Record<AlertLevel, number> = { VERDE: 0, AMARILLO: 1, ROJO: 2 };
  return readings.reduce<AlertLevel>(
    (max, r) => (order[r.alert_level] > order[max] ? r.alert_level : max),
    "VERDE"
  );
}

function latestBySensor(readings: SensorReading[]) {
  const map = new Map<string, SensorReading>();
  for (const r of readings) {
    if (!map.has(r.sensor_type)) map.set(r.sensor_type, r);
  }
  return Object.fromEntries(map);
}

export default function CentroDeOperaciones() {
  const { data: readings, isLoading: loadingR } = useReadings(100);
  const { data: alerts, isLoading: loadingA } = useAlerts(5);
  const { data: forecast, isLoading: loadingF } = useForecast(5, 7);
  const { data: kpis1, isLoading: loadingK } = useKpisNivel1();
  const { setSelectedZone } = useAppStore();

  const level = useMemo(() => (readings ? globalLevel(readings) : "VERDE"), [readings]);
  const latest = useMemo(() => (readings ? latestBySensor(readings) : {}), [readings]);

  const turbidityData = useMemo(
    () =>
      (readings ?? [])
        .filter((r) => r.sensor_type === "turbidity")
        .slice(0, 48)
        .reverse()
        .map((r) => ({
          date: format(new Date(r.recorded_at), "HH:mm", { locale: es }),
          value: parseFloat(String(r.measured_value)),
          level: r.alert_level,
        })),
    [readings]
  );

  const forecastData = useMemo(
    () =>
      (forecast?.forecasts ?? []).map((f) => ({
        date: f.date,
        p10: f.p10,
        p50: f.p50,
        p90: f.p90,
      })),
    [forecast]
  );

  const activeAlerts = (alerts ?? []).filter((a) => !a.acknowledged).slice(0, 5);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Centro de Operaciones</h1>
          <p className="text-sm text-muted-foreground">Embalse Aguada Blanca · Cuenca Alta Chili · Arequipa, Perú</p>
        </div>
        <AlertBadge level={level} className="text-sm px-3 py-1" />
      </div>

      {/* ROW 1 – KPIs operativos */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {loadingK ? (
          Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-28" />)
        ) : (
          <>
            <KpiCard
              titulo="ISE · Índice de Susceptibilidad a la Erosión"
              valor={kpis1 ? String(kpis1.ise_score) : "74"}
              unidad="/ 100"
              tipo="medido"
              formula="Categoría (Bajo/Medio/Alto/Crítico) + score 0–100 · Modelo B"
              fuente="recommendation-engine · §9.2 DT v4"
            />
            <KpiCard
              titulo="VEAS · Volumen Estimado de Aporte de Sedimentos"
              valor={kpis1 ? kpis1.veas_m3_day.toLocaleString() : "1,240"}
              unidad="m³/d"
              tipo="medido"
              formula="Output Modelo A horizonte 1 día"
              fuente="ml-engine · §9.2 DT v4"
            />
            <KpiCard
              titulo="T_arr · Tiempo de Arribo Alerta Temprana"
              valor={kpis1 ? String(kpis1.t_arr_hours) : "18"}
              unidad="horas"
              tipo="medido"
              formula="Δ(detección → arribo bocatoma) · Modelo A + cinemática"
              fuente="ml-engine · §9.2 DT v4"
            />
          </>
        )}
      </div>

      {/* ROW 2 – Mapa + Sensores + Alertas */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        {/* Mini-mapa (3/5) */}
        <div className="lg:col-span-3">
          <Card>
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between">
                <CardTitle className="text-sm font-medium">Cuenca Alta del Chili — Riesgo erosivo</CardTitle>
                <Link href="/territorio" className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors">
                  Ver mapa completo <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
            </CardHeader>
            <CardContent>
              <MapWidget
                zones={DEMO_ZONES}
                height="280px"
                onZoneClick={(z) => setSelectedZone(z.subbasin_id)}
                interactive
              />
            </CardContent>
          </Card>
        </div>

        {/* Sensores + Alertas (2/5) */}
        <div className="lg:col-span-2 space-y-4">
          {/* Sensores en vivo */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-medium flex items-center gap-2">
                <Waves className="h-4 w-4 text-primary" />
                Sensores en vivo
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {loadingR ? (
                Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-8" />)
              ) : (
                [
                  { key: "turbidity", label: "Turbidez", icon: "〰", unit: "NTU" },
                  { key: "water_level", label: "Nivel", icon: "📏", unit: "m" },
                  { key: "rainfall", label: "Lluvia 24h", icon: "🌧", unit: "mm" },
                  { key: "flow", label: "Caudal", icon: "〽", unit: "m³/s" },
                ].map(({ key, label, icon, unit }) => {
                  const r = latest[key];
                  return (
                    <div key={key} className="flex items-center justify-between py-1">
                      <div className="flex items-center gap-2 text-sm">
                        <span>{icon}</span>
                        <span>{label}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-sm">
                          {r ? `${parseFloat(String(r.measured_value)).toFixed(1)} ${unit}` : "—"}
                        </span>
                        {r && <AlertBadge level={r.alert_level} showLabel={false} />}
                      </div>
                    </div>
                  );
                })
              )}
            </CardContent>
          </Card>

          {/* Alertas activas */}
          <Card>
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between">
                <CardTitle className="text-sm font-medium flex items-center gap-2">
                  <Bell className="h-4 w-4 text-secondary" />
                  Alertas activas
                </CardTitle>
                <Link href="/admin/alertas" className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors">
                  Ver todas <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
            </CardHeader>
            <CardContent className="space-y-2">
              {loadingA ? (
                Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-8" />)
              ) : activeAlerts.length === 0 ? (
                <p className="text-xs text-muted-foreground italic">Sin alertas activas</p>
              ) : (
                activeAlerts.map((alert) => (
                  <div key={alert.alert_id} className="flex items-center justify-between py-1 text-xs">
                    <AlertBadge level={alert.alert_level} />
                    <span className="capitalize text-muted-foreground">{alert.sensor_type}</span>
                    <span className="font-medium">
                      {parseFloat(String(alert.measured_value)).toFixed(1)} {alert.unit}
                    </span>
                    <span className="text-muted-foreground/60">
                      {format(new Date(alert.created_at), "HH:mm", { locale: es })}
                    </span>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* ROW 3 – Gráfico turbidez + Pronóstico compacto */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <TimeseriesChart
          title="Turbidez — últimas 48 h (NTU)"
          data={turbidityData}
          dataKey="value"
          unit="NTU"
          color="var(--secondary)"
          threshold={{ value: 200, label: "200 NTU (RN-02)" }}
          height={200}
        />
        <TimeseriesChart
          title="Pronóstico de sedimentos 7 días — banda p10/p50/p90"
          data={forecastData}
          dataKey="p50"
          unit="t/ha/d"
          color="var(--agua)"
          bandKeys={{ low: "p10", high: "p90" }}
          threshold={forecast ? { value: forecast.threshold_daily, label: "RN-08" } : undefined}
          height={200}
        />
      </div>
    </div>
  );
}
