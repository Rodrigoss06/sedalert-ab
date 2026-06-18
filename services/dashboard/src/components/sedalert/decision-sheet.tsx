"use client";
import {
  Accordion, AccordionContent, AccordionItem, AccordionTrigger,
} from "@/components/ui/accordion";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { RiskBadge } from "./risk-badge";
import { ValidationSeal } from "./validation-seal";
import { HorizonColumns } from "./horizon-columns";
import type { DecisionSheet as DS } from "@/types";
import { format } from "date-fns";
import { es } from "date-fns/locale";

export function DecisionSheetView({ sheet }: { sheet: DS }) {
  const featExpl = Object.entries(sheet.model_b_explanation ?? {})
    .sort(([, a], [, b]) => b - a)
    .slice(0, 4);

  return (
    <div className="space-y-4">
      {/* Meta */}
      <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
        <span>Ficha generada: {format(new Date(sheet.generated_at), "dd MMM yyyy HH:mm", { locale: es })}</span>
        <span>·</span>
        <span>Modelo A v{sheet.model_a_version}</span>
        <span>·</span>
        <span>Catálogo v{sheet.catalog_version}</span>
      </div>

      <Accordion multiple defaultValue={["diag", "alt"]}>
        {/* Capa 1 – Diagnóstico */}
        <AccordionItem value="diag">
          <AccordionTrigger className="text-sm font-semibold">
            Capa 1 — Diagnóstico
          </AccordionTrigger>
          <AccordionContent>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
              {[
                { label: "RUSLE", value: `${sheet.rusle_tha_year?.toFixed(1)} t/ha/año` },
                { label: "SWAT", value: `${sheet.swat_m3_day?.toFixed(0)} m³/d` },
                { label: "NDVI", value: sheet.ndvi?.toFixed(2) },
                { label: "Pendiente", value: `${sheet.slope_deg?.toFixed(1)}°` },
              ].map((m) => (
                <div key={m.label} className="rounded-md bg-muted px-3 py-2">
                  <p className="text-xs text-muted-foreground">{m.label}</p>
                  <p className="text-sm font-semibold">{m.value}</p>
                </div>
              ))}
            </div>
            <p className="text-sm mb-2">
              <span className="font-medium">Causa dominante: </span>
              <Badge variant="secondary">{sheet.dominant_cause}</Badge>
            </p>
            {featExpl.length > 0 && (
              <div className="text-xs text-muted-foreground">
                Explicabilidad Modelo B:&nbsp;
                {featExpl.map(([k, v]) => `${k} (${(v * 100).toFixed(0)}%)`).join(" · ")}
              </div>
            )}
          </AccordionContent>
        </AccordionItem>

        {/* Capa 2 – Alternativas */}
        <AccordionItem value="alt">
          <AccordionTrigger className="text-sm font-semibold">
            Capa 2 — Alternativas priorizadas
          </AccordionTrigger>
          <AccordionContent className="space-y-3">
            <ValidationSeal />
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>#</TableHead>
                  <TableHead>Solución</TableHead>
                  <TableHead className="text-right">Score</TableHead>
                  <TableHead>Costo</TableHead>
                  <TableHead>Reducción</TableHead>
                  <TableHead>Horizonte</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sheet.alternatives.map((alt, i) => (
                  <TableRow key={alt.solution.solution_id}>
                    <TableCell className="font-medium">{i + 1}</TableCell>
                    <TableCell>
                      <div>
                        <p className="font-medium text-sm">{alt.solution.name}</p>
                        <p className="text-xs text-muted-foreground capitalize">{alt.solution.category}</p>
                      </div>
                    </TableCell>
                    <TableCell className="text-right font-semibold">{alt.score}</TableCell>
                    <TableCell className="capitalize text-xs">{alt.solution.cost_level}</TableCell>
                    <TableCell className="text-xs">{alt.solution.permanence_years} años</TableCell>
                    <TableCell>
                      <Badge variant="outline" className="text-xs capitalize">
                        {alt.horizon.replace("_", " ")}
                      </Badge>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </AccordionContent>
        </AccordionItem>

        {/* Capa 3 – Recomendación contextual */}
        <AccordionItem value="rec">
          <AccordionTrigger className="text-sm font-semibold">
            Capa 3 — Recomendación contextual
          </AccordionTrigger>
          <AccordionContent className="space-y-3">
            <p className="text-sm">{sheet.contextual_recommendation}</p>
            {sheet.synergy_combos?.length > 0 && (
              <div>
                <p className="text-xs font-medium mb-1">Combinaciones sinérgicas:</p>
                <ul className="list-disc list-inside text-xs text-muted-foreground space-y-1">
                  {sheet.synergy_combos.map((c, i) => <li key={i}>{c}</li>)}
                </ul>
              </div>
            )}
            {sheet.required_validations?.length > 0 && (
              <div>
                <p className="text-xs font-medium mb-1">Validaciones previas requeridas:</p>
                <ul className="list-disc list-inside text-xs text-muted-foreground space-y-1">
                  {sheet.required_validations.map((v, i) => <li key={i}>{v}</li>)}
                </ul>
              </div>
            )}
          </AccordionContent>
        </AccordionItem>
      </Accordion>

      {/* Horizontes RN-18 */}
      <div className="pt-2">
        <h3 className="text-sm font-semibold mb-3">Horizontes del Plan (RN-18)</h3>
        <HorizonColumns alternatives={sheet.alternatives} />
      </div>
    </div>
  );
}
