"use client";
import { useState } from "react";
import { Bell, FlaskConical, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Skeleton } from "@/components/ui/skeleton";
import { AlertRow } from "@/components/sedalert/alert-row";
import { useAlerts, useAcknowledgeAlert, useSendTestAlert } from "@/lib/hooks/use-alerts";
import type { AlertLevel } from "@/types";

export default function AlertasAdmin() {
  const [filter, setFilter] = useState<AlertLevel | "ALL">("ALL");
  const { data: alerts, isLoading } = useAlerts(100);
  const { mutate: ack, isPending: acking } = useAcknowledgeAlert();
  const { mutate: test, isPending: testing } = useSendTestAlert();

  const filtered = (alerts ?? []).filter((a) => filter === "ALL" || a.alert_level === filter);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <Bell className="h-6 w-6 text-secondary" />
            Historial de Alertas
          </h1>
          <p className="text-sm text-muted-foreground">RN-05 · Motor evalúa sensor_readings cada 30 s</p>
        </div>
        <Button variant="outline" onClick={() => test()} disabled={testing}>
          {testing ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <FlaskConical className="mr-2 h-4 w-4" />}
          Alerta de prueba
        </Button>
      </div>

      <div className="flex items-center gap-2">
        <Select value={filter} onValueChange={(v) => setFilter(v as AlertLevel | "ALL")}>
          <SelectTrigger className="w-36 h-8 text-xs">
            <SelectValue placeholder="Nivel" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="ALL">Todos</SelectItem>
            <SelectItem value="ROJO">ROJO</SelectItem>
            <SelectItem value="AMARILLO">AMARILLO</SelectItem>
            <SelectItem value="VERDE">VERDE</SelectItem>
          </SelectContent>
        </Select>
        <span className="text-xs text-muted-foreground">{filtered.length} registros</span>
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-10" />)}
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Nivel</TableHead>
              <TableHead>Sensor</TableHead>
              <TableHead>Valor</TableHead>
              <TableHead>Umbral</TableHead>
              <TableHead>Timestamp</TableHead>
              <TableHead>Acción</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filtered.map((alert) => (
              <AlertRow
                key={alert.alert_id}
                alert={alert}
                onAck={ack}
                acking={acking}
              />
            ))}
            {filtered.length === 0 && (
              <TableRow>
                <td colSpan={6} className="text-center text-muted-foreground text-sm py-8">
                  Sin alertas con el filtro actual
                </td>
              </TableRow>
            )}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
