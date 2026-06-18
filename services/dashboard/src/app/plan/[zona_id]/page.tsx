"use client";
import { useState } from "react";
import { useParams } from "next/navigation";
import { ClipboardEdit, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Skeleton } from "@/components/ui/skeleton";
import { RiskBadge } from "@/components/sedalert/risk-badge";
import { DecisionSheetView } from "@/components/sedalert/decision-sheet";
import { useDecisionSheets, useSolutions, useRegisterIntervention } from "@/lib/hooks/use-decision-sheet";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import type { RiskClass } from "@/types";

const interventionSchema = z.object({
  solution_id: z.string().min(1, "Selecciona una solución"),
  planned_start: z.string().min(1, "Ingresa la fecha de inicio"),
  notes: z.string().optional(),
});
type InterventionForm = z.infer<typeof interventionSchema>;

const ZONE_NAMES: Record<number, string> = {
  1: "Sumbay", 2: "Pillones", 3: "Imata Oeste", 4: "Pañe Norte", 5: "Bocatoma",
};

export default function PlanDeAccion() {
  const { zona_id } = useParams<{ zona_id: string }>();
  const subbasinId = parseInt(zona_id, 10);
  const [dialogOpen, setDialogOpen] = useState(false);

  const { data: sheets, isLoading } = useDecisionSheets(subbasinId);
  const { data: solutions } = useSolutions();
  const { mutate: register, isPending: registering } = useRegisterIntervention();

  const form = useForm<InterventionForm>({
    resolver: zodResolver(interventionSchema),
    defaultValues: { solution_id: "", planned_start: "", notes: "" },
  });

  const sheet = sheets?.[0]; // most recent sheet for this zone
  const zoneName = ZONE_NAMES[subbasinId] ?? `Subcuenca ${subbasinId}`;
  const zoneClass = (sheet?.zone_class ?? 3) as RiskClass;

  const onSubmit = (values: InterventionForm) => {
    register(
      {
        subbasin_id: subbasinId,
        solution_id: values.solution_id,
        sheet_id: sheet?.sheet_id,
        planned_start: values.planned_start,
        status: "planned",
        notes: values.notes,
      },
      {
        onSuccess: () => {
          setDialogOpen(false);
          form.reset();
        },
      }
    );
  };

  return (
    <div className="space-y-6 max-w-5xl">
      {/* Header zona */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Plan de Acción — {zoneName}</h1>
          <p className="text-sm text-muted-foreground">
            Subcuenca {subbasinId} · Cuenca Alta del Chili
          </p>
        </div>
        <div className="flex items-center gap-3">
          <RiskBadge zoneClass={zoneClass} className="text-sm px-3 py-1" />

          {/* Dialog Registrar Ejecución – Escenario D */}
          <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
            <DialogTrigger>
              <span className="inline-flex items-center gap-2 rounded-lg bg-secondary px-3 py-2 text-sm font-medium text-secondary-foreground hover:opacity-90 transition-opacity cursor-pointer">
                <ClipboardEdit className="h-4 w-4" />
                Registrar Ejecución
              </span>
            </DialogTrigger>
            <DialogContent className="sm:max-w-md">
              <DialogHeader>
                <DialogTitle>Registrar Intervención Ejecutada (RF-22)</DialogTitle>
              </DialogHeader>
              <Form {...form}>
                <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
                  <FormField
                    control={form.control}
                    name="solution_id"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Tipo de intervención</FormLabel>
                        <Select onValueChange={field.onChange} defaultValue={field.value}>
                          <FormControl>
                            <SelectTrigger>
                              <SelectValue placeholder="Seleccionar del catálogo…" />
                            </SelectTrigger>
                          </FormControl>
                          <SelectContent>
                            {(solutions ?? []).map((s) => (
                              <SelectItem key={s.solution_id} value={s.solution_id}>
                                {s.name}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="planned_start"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Fecha de inicio planificada</FormLabel>
                        <FormControl>
                          <Input type="date" {...field} />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="notes"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Notas (opcional)</FormLabel>
                        <FormControl>
                          <Textarea placeholder="Ubicación exacta, ejecutor, condiciones…" {...field} />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <div className="flex justify-end gap-2">
                    <Button type="button" variant="outline" onClick={() => setDialogOpen(false)}>
                      Cancelar
                    </Button>
                    <Button type="submit" disabled={registering}>
                      {registering && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                      Registrar
                    </Button>
                  </div>
                </form>
              </Form>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {/* Ficha de Decisión */}
      {isLoading ? (
        <div className="space-y-4">
          <Skeleton className="h-12" />
          <Skeleton className="h-64" />
          <Skeleton className="h-48" />
        </div>
      ) : sheet ? (
        <DecisionSheetView sheet={sheet} />
      ) : (
        <div className="rounded-lg border border-dashed p-12 text-center">
          <p className="text-muted-foreground text-sm">
            No hay Ficha de Decisión generada para esta zona todavía.
          </p>
          <p className="text-xs text-muted-foreground mt-1">
            Ejecuta el clasificador (Modelo B) para generar la ficha (RN-06).
          </p>
        </div>
      )}
    </div>
  );
}
