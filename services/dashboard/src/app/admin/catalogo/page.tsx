"use client";
import { BookOpen } from "lucide-react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ValidationSeal } from "@/components/sedalert/validation-seal";
import { useSolutions } from "@/lib/hooks/use-decision-sheet";

export default function CatalogoAdmin() {
  const { data: solutions, isLoading } = useSolutions();

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <BookOpen className="h-6 w-6 text-accent" />
          Catálogo de Soluciones
        </h1>
        <p className="text-sm text-muted-foreground">
          RF-21 · Catálogo administrable en DB (solutions_catalog) — nunca hardcoded en código
        </p>
      </div>

      <ValidationSeal compact />

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-10" />)}
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Código</TableHead>
              <TableHead>Nombre</TableHead>
              <TableHead>Categoría</TableHead>
              <TableHead className="text-right">Score efect.</TableHead>
              <TableHead className="text-right">Score factib.</TableHead>
              <TableHead>Costo</TableHead>
              <TableHead>Estado</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(solutions ?? []).map((s) => (
              <TableRow key={s.solution_id}>
                <TableCell className="font-mono text-xs">{s.code}</TableCell>
                <TableCell className="text-sm font-medium max-w-xs">{s.name}</TableCell>
                <TableCell>
                  <Badge variant="outline" className="text-xs capitalize">{s.category}</Badge>
                </TableCell>
                <TableCell className="text-right text-sm">{(s.effectiveness_score * 100).toFixed(0)}%</TableCell>
                <TableCell className="text-right text-sm">{(s.feasibility_score * 100).toFixed(0)}%</TableCell>
                <TableCell className="capitalize text-xs">{s.cost_level}</TableCell>
                <TableCell>
                  <Badge variant={s.is_active ? "default" : "secondary"} className="text-xs">
                    {s.is_active ? "Activa" : "Deprecada"}
                  </Badge>
                </TableCell>
              </TableRow>
            ))}
            {!solutions?.length && (
              <TableRow>
                <TableCell colSpan={7} className="text-center text-muted-foreground py-8 text-sm">
                  Sin soluciones en el catálogo. Ejecuta <code className="text-xs">./scripts/seed-catalog.sh</code>
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
