"use client";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { KpiCard } from "@/components/sedalert/kpi-card";
import { useKpisNivel2 } from "@/lib/hooks/use-forecast";
import { useInterventions } from "@/lib/hooks/use-decision-sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { format } from "date-fns";
import { es } from "date-fns/locale";
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, ReferenceLine,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

/* ENSO historical + projected data */
const ENSO_DATA = [
  { year: "2015", oni: 2.1, phase: "El Niño", sed_delta: +18 },
  { year: "2016", oni: 0.6, phase: "Neutro",  sed_delta: 0 },
  { year: "2017", oni: -0.9, phase: "La Niña", sed_delta: -12 },
  { year: "2018", oni: 0.1, phase: "Neutro",  sed_delta: 0 },
  { year: "2019", oni: 0.5, phase: "Neutro",  sed_delta: +3 },
  { year: "2020", oni: -1.3, phase: "La Niña", sed_delta: -15 },
  { year: "2021", oni: -0.8, phase: "La Niña", sed_delta: -11 },
  { year: "2022", oni: -0.4, phase: "Neutro",  sed_delta: 0 },
  { year: "2023", oni: 1.8, phase: "El Niño", sed_delta: +21 },
  { year: "2024", oni: 0.3, phase: "Neutro",  sed_delta: +2 },
  { year: "2025", oni: -0.2, phase: "Neutro",  sed_delta: 0 },
  { year: "2026", oni: -0.6, phase: "Neutro",  sed_delta: -5 },
  { year: "2027", oni: -1.2, phase: "La Niña (proyectado)", sed_delta: -18 },
  { year: "2028", oni: -0.9, phase: "La Niña (proyectado)", sed_delta: -14 },
];

export default function VisionEstrategica() {
  const { data: kpis2, isLoading } = useKpisNivel2();
  const { data: interventions } = useInterventions();

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Visión Estratégica</h1>
        <p className="text-sm text-muted-foreground">
          KPIs Nivel 2 · Solo para gerencia, inversores y jurado (§9.3 DT v4) — separación estricta de KPIs Nivel 1 (§9.4)
        </p>
      </div>

      <Tabs defaultValue="kpis">
        <TabsList>
          <TabsTrigger value="kpis">KPIs Estratégicos</TabsTrigger>
          <TabsTrigger value="enso">Calendario ENSO</TabsTrigger>
          <TabsTrigger value="intervenciones">Historial de Intervenciones</TabsTrigger>
        </TabsList>

        {/* KPIs Estratégicos */}
        <TabsContent value="kpis" className="space-y-6 mt-4">
          <section>
            <h2 className="text-sm font-semibold text-muted-foreground mb-3 uppercase tracking-wide">
              Financiero
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {isLoading ? (
                Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-32" />)
              ) : (
                <>
                  <KpiCard
                    titulo="Costo Evitado por Mantenimiento Correctivo"
                    valor={kpis2 ? `USD ${(kpis2.cost_avoided_usd / 1e6).toFixed(1)}M` : "USD 2.1M"}
                    unidad="/ año"
                    tipo="proyectado"
                    formula="Σ (costo_dragado_evitado + mantenimiento_correctivo_evitado)"
                    fuente="§9.3-A DT v4 · Baseline AUTODEMA"
                    variant="estrategico"
                  />
                  <KpiCard
                    titulo="Eficiencia del Gasto en la Cuenca"
                    valor={kpis2 ? `1:${kpis2.spending_efficiency_ratio.toFixed(1)}` : "1:4.2"}
                    tipo="proyectado"
                    formula="costo_unitario_corrección / costo_unitario_prevención"
                    fuente="§9.3-A DT v4 · Catálogo + intervenciones"
                    variant="estrategico"
                  />
                  <KpiCard
                    titulo="SROI proyectado"
                    valor={kpis2 ? `1:${kpis2.sroi_projected.toFixed(1)}` : "1:3.8"}
                    tipo="proyectado"
                    formula="Σ valor_social / inversión (metodología SVI)"
                    fuente="§9.3-A DT v4 · Social Value International"
                    variant="estrategico"
                  />
                </>
              )}
            </div>
          </section>

          <section>
            <h2 className="text-sm font-semibold text-muted-foreground mb-3 uppercase tracking-wide">
              Continuidad y Seguridad Hídrica
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {isLoading ? (
                Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-32" />)
              ) : (
                <>
                  <KpiCard
                    titulo="Preservación del Volumen Útil del Embalse"
                    valor={kpis2 ? `${kpis2.volume_preservation_pct.toFixed(1)}%` : "68%"}
                    delta="-0.4%/año sin sistema"
                    deltaPositive={false}
                    tipo="medido"
                    formula="(volumen_actual / 30 hm³) × 100 · AUTODEMA"
                    fuente="§9.3-B DT v4 · Batimetría"
                    variant="estrategico"
                  />
                  <KpiCard
                    titulo="HPNE · Horas de Parada No Programada Evitadas"
                    valor={kpis2 ? `${kpis2.hpne_hours}` : "142"}
                    unidad="h/año"
                    tipo="medido"
                    formula="Σ horas operativas mantenidas gracias a alertas tempranas"
                    fuente="§9.3-B DT v4 · Registro de alertas"
                    variant="estrategico"
                  />
                  <KpiCard
                    titulo="Vida útil del embalse extendida"
                    valor={kpis2 ? `+${kpis2.life_extension_years}` : "+8"}
                    unidad="años"
                    tipo="proyectado"
                    formula="Proyección capacidad con vs. sin sistema"
                    fuente="§9.3-B DT v4 · Modelo de proyección"
                    variant="estrategico"
                  />
                </>
              )}
            </div>
          </section>

          <section>
            <h2 className="text-sm font-semibold text-muted-foreground mb-3 uppercase tracking-wide">
              Impacto Social y Gobernanza
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {isLoading ? (
                Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-32" />)
              ) : (
                <>
                  <KpiCard
                    titulo="IPIS · Índice de Precisión en la Inversión Social"
                    valor={kpis2 ? `${kpis2.ipis_pct.toFixed(0)}%` : "78%"}
                    tipo="proyectado"
                    formula="(presupuesto_MERESE_zonas_críticas / presupuesto_MERESE_total) × 100"
                    fuente="§9.3-C DT v4 · Registro MERESE + Modelo B"
                    variant="estrategico"
                  />
                  <KpiCard
                    titulo="Población beneficiada"
                    valor={kpis2 ? `~${(kpis2.population_benefited / 1e6).toFixed(1)}M` : "~1M"}
                    unidad="hab."
                    tipo="estatico"
                    formula="Habitantes en distritos dependientes del sistema Chili (41 distritos)"
                    fuente="§9.3-C DT v4 · INGEMMET H-15 (2022)"
                    variant="estrategico"
                  />
                  <KpiCard
                    titulo="Hectáreas con intervención priorizada técnicamente"
                    valor={kpis2 ? `${kpis2.hectares_prioritized}` : "240"}
                    unidad="ha"
                    tipo="medido"
                    formula="Σ ha intervenidas vía Ficha de Decisión (RF-20)"
                    fuente="§9.3-C DT v4 · Registro de intervenciones"
                    variant="estrategico"
                  />
                </>
              )}
            </div>
          </section>

          <p className="text-xs text-muted-foreground">
            §9.4 DT v4 — Estos KPIs son exclusivos de la vista Estratégica. Los KPIs Nivel 1 (ISE, VEAS, T_arr) están en Centro de Operaciones. No mezclar audiencias.
          </p>
        </TabsContent>

        {/* Calendario ENSO */}
        <TabsContent value="enso" className="mt-4">
          <div className="space-y-4">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-medium">
                  ONI (Oceanic Niño Index) 2015–2028 · Impacto en sedimentación
                </CardTitle>
              </CardHeader>
              <CardContent>
                <ResponsiveContainer width="100%" height={280}>
                  <AreaChart data={ENSO_DATA} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="year" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip
                      contentStyle={{ background: "var(--card)", border: "1px solid var(--border)", fontSize: 11 }}
                      // eslint-disable-next-line @typescript-eslint/no-explicit-any
                    formatter={(v: any) => [v] as any}
                    />
                    <ReferenceLine y={0.5}  stroke="var(--alert-rojo)"     strokeDasharray="4 4" label={{ value: "El Niño", fontSize: 10, fill: "var(--alert-rojo)" }} />
                    <ReferenceLine y={-0.5} stroke="var(--primary)"        strokeDasharray="4 4" label={{ value: "La Niña", fontSize: 10, fill: "var(--primary)" }} />
                    <ReferenceLine x="2026" stroke="var(--muted-foreground)" strokeDasharray="2 2" label={{ value: "Hoy", fontSize: 9 }} />
                    <Area type="monotone" dataKey="oni" stroke="var(--agua)" fill="var(--agua)" fillOpacity={0.3} name="ONI" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <Card className="border-alert-rojo">
                <CardContent className="pt-4">
                  <p className="text-xs font-semibold text-alert-rojo mb-1">El Niño · RIESGO ALTO</p>
                  <p className="text-sm">ONI &gt; +0.5°C · Lluvias intensas en cuenca alta · Sedimentación +15–25%</p>
                  <p className="text-xs text-muted-foreground mt-1">Último: 2023 (ONI 1.8)</p>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="pt-4">
                  <p className="text-xs font-semibold text-muted-foreground mb-1">Neutro</p>
                  <p className="text-sm">-0.5 ≤ ONI ≤ +0.5°C · Patrón estacional normal</p>
                  <p className="text-xs text-muted-foreground mt-1">Estado actual: 2025-2026</p>
                </CardContent>
              </Card>
              <Card className="border-primary">
                <CardContent className="pt-4">
                  <p className="text-xs font-semibold text-primary mb-1">La Niña · VENTANA ESTRATÉGICA</p>
                  <p className="text-sm">ONI &lt; -0.5°C · Menor precipitación · Momento óptimo para obras</p>
                  <p className="text-xs text-muted-foreground mt-1">Proyectado: 2027–2028</p>
                </CardContent>
              </Card>
            </div>
          </div>
        </TabsContent>

        {/* Historial Intervenciones */}
        <TabsContent value="intervenciones" className="mt-4">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Zona</TableHead>
                <TableHead>Solución</TableHead>
                <TableHead>Inicio planificado</TableHead>
                <TableHead>Estado</TableHead>
                <TableHead>Baseline (t/ha)</TableHead>
                <TableHead>Post (t/ha)</TableHead>
                <TableHead>Efectividad</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(interventions ?? []).length === 0 ? (
                <TableRow>
                  <TableCell colSpan={7} className="text-center text-muted-foreground text-sm py-8">
                    Sin intervenciones registradas todavía. Usa "Registrar Ejecución" en /plan/[zona_id].
                  </TableCell>
                </TableRow>
              ) : (
                (interventions ?? []).map((inv) => (
                  <TableRow key={inv.intervention_id}>
                    <TableCell>Subcuenca {inv.subbasin_id}</TableCell>
                    <TableCell className="text-sm">{inv.solution_name ?? inv.solution_id.slice(0, 8)}</TableCell>
                    <TableCell className="text-xs">
                      {inv.planned_start ? format(new Date(inv.planned_start), "dd/MM/yyyy", { locale: es }) : "—"}
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline" className="capitalize text-xs">{inv.status}</Badge>
                    </TableCell>
                    <TableCell>{inv.baseline_sed_tha?.toFixed(1) ?? "—"}</TableCell>
                    <TableCell>{inv.post_sed_tha?.toFixed(1) ?? "—"}</TableCell>
                    <TableCell>
                      {inv.effectiveness_pct != null ? (
                        <span className="font-semibold text-alert-verde">
                          {inv.effectiveness_pct.toFixed(0)}%
                        </span>
                      ) : "—"}
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </TabsContent>
      </Tabs>
    </div>
  );
}
