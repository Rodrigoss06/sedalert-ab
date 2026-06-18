"use client";
import { useState } from "react";
import Link from "next/link";
import { ArrowRight, BarChart3 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { MapWidget } from "@/components/sedalert/map-widget";
import { RiskBadge } from "@/components/sedalert/risk-badge";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from "recharts";
import type { RiskClass } from "@/types";
import { useAppStore } from "@/lib/store";

interface ZoneRow { subbasin_id: number; name: string; zone_class: RiskClass; rusle_tha_year: number; swat_m3_day: number; ndvi: number; slope_deg: number; lat: number; lng: number; }
const ZONES: ZoneRow[] = [
  { subbasin_id: 1, name: "Sumbay",       zone_class: 2 as RiskClass, rusle_tha_year: 28.4,  swat_m3_day: 310,  ndvi: 0.34, slope_deg: 18.2, lat: -15.62, lng: -71.05 },
  { subbasin_id: 2, name: "Pillones",     zone_class: 2 as RiskClass, rusle_tha_year: 34.1,  swat_m3_day: 420,  ndvi: 0.29, slope_deg: 22.1, lat: -15.75, lng: -71.10 },
  { subbasin_id: 3, name: "Imata Oeste",  zone_class: 3 as RiskClass, rusle_tha_year: 187.3, swat_m3_day: 1420, ndvi: 0.18, slope_deg: 28.4, lat: -15.85, lng: -70.85 },
  { subbasin_id: 4, name: "Pañe Norte",   zone_class: 1 as RiskClass, rusle_tha_year: 8.2,   swat_m3_day: 85,   ndvi: 0.52, slope_deg: 12.0, lat: -15.50, lng: -70.95 },
  { subbasin_id: 5, name: "Bocatoma",     zone_class: 3 as RiskClass, rusle_tha_year: 142.7, swat_m3_day: 980,  ndvi: 0.22, slope_deg: 24.7, lat: -15.92, lng: -71.20 },
];

const RUSLE_COLORS: Record<RiskClass, string> = {
  1: "var(--alert-verde)",
  2: "var(--alert-amarillo)",
  3: "var(--alert-rojo)",
  4: "var(--alert-critico)",
};

export default function AnalisisTerritorial() {
  const { setSelectedZone } = useAppStore();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [layerFilter, setLayerFilter] = useState<string>("all");

  const selectedZone = ZONES.find((z) => z.subbasin_id === selectedId);
  const isActionable = selectedZone && selectedZone.zone_class >= 3;

  const histData = ZONES.map((z) => ({
    name: z.name.split(" ")[0],
    rusle: z.rusle_tha_year,
    zoneClass: z.zone_class,
  })).sort((a, b) => b.rusle - a.rusle);

  const handleZoneClick = (zone: { subbasin_id: number }) => {
    setSelectedId(zone.subbasin_id);
    setSelectedZone(zone.subbasin_id);
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Análisis Territorial</h1>
        <p className="text-sm text-muted-foreground">Cuenca alta del Chili · Mapa de riesgo erosivo y sensores IoT</p>
      </div>

      {/* Toolbar */}
      <div className="flex flex-wrap gap-2 items-center">
        <Select value={layerFilter} onValueChange={(v) => v && setLayerFilter(v)}>
          <SelectTrigger className="w-40 h-8 text-xs">
            <SelectValue placeholder="Capa" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Todas las capas</SelectItem>
            <SelectItem value="rusle">RUSLE</SelectItem>
            <SelectItem value="sensors">Sensores IoT</SelectItem>
          </SelectContent>
        </Select>
        <Badge variant="outline" className="text-xs">RUSLE · RN-08</Badge>
        <Badge variant="outline" className="text-xs">Sin compuerta de flushing · RN-14</Badge>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Mapa (2/3) */}
        <div className="lg:col-span-2">
          <MapWidget
            zones={ZONES}
            onZoneClick={handleZoneClick}
            selectedZoneId={selectedId}
            height="520px"
            interactive
          />
        </div>

        {/* Panel lateral (1/3) */}
        <div className="space-y-4">
          {selectedZone ? (
            <Card className="border-primary/30">
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-base">{selectedZone.name}</CardTitle>
                  <RiskBadge zoneClass={selectedZone.zone_class} />
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="grid grid-cols-2 gap-2">
                  {[
                    { label: "RUSLE", value: `${selectedZone.rusle_tha_year} t/ha/año` },
                    { label: "SWAT",  value: `${selectedZone.swat_m3_day} m³/d` },
                    { label: "NDVI",  value: selectedZone.ndvi.toFixed(2) },
                    { label: "Pendiente", value: `${selectedZone.slope_deg}°` },
                  ].map((m) => (
                    <div key={m.label} className="rounded-md bg-muted px-3 py-2">
                      <p className="text-xs text-muted-foreground">{m.label}</p>
                      <p className="text-sm font-semibold">{m.value}</p>
                    </div>
                  ))}
                </div>

                {isActionable && (
                  <Link
                    href={`/plan/${selectedZone.subbasin_id}`}
                    className="flex w-full items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/80 transition-colors"
                  >
                    Ver Plan de Acción
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                )}
                {!isActionable && (
                  <p className="text-xs text-muted-foreground text-center">
                    Zona de riesgo Bajo/Medio — plan de acción no requerido
                  </p>
                )}
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardContent className="pt-6 text-center text-sm text-muted-foreground">
                Haz clic en una zona del mapa para ver el diagnóstico
              </CardContent>
            </Card>
          )}

          {/* Histograma */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-medium flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-primary" />
                RUSLE por subcuenca (t/ha/año)
              </CardTitle>
            </CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={180}>
                <BarChart data={histData} layout="vertical" margin={{ left: 8, right: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="var(--border)" />
                  <XAxis type="number" tick={{ fontSize: 10 }} />
                  <YAxis dataKey="name" type="category" tick={{ fontSize: 10 }} width={55} />
                  <Tooltip
                    formatter={(v: unknown) => [`${v} t/ha/año`, "RUSLE"]}
                    contentStyle={{ background: "var(--card)", border: "1px solid var(--border)", fontSize: 11 }}
                  />
                  <Bar dataKey="rusle" radius={[0, 3, 3, 0]}>
                    {histData.map((entry, i) => (
                      <Cell key={i} fill={RUSLE_COLORS[entry.zoneClass]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
