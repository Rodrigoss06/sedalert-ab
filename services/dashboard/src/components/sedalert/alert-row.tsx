"use client";
import { TableCell, TableRow } from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { AlertBadge } from "./alert-badge";
import type { Alert } from "@/types";
import { format } from "date-fns";
import { es } from "date-fns/locale";

interface AlertRowProps {
  alert: Alert;
  onAck?: (id: string) => void;
  acking?: boolean;
}

export function AlertRow({ alert, onAck, acking }: AlertRowProps) {
  return (
    <TableRow>
      <TableCell>
        <AlertBadge level={alert.alert_level} />
      </TableCell>
      <TableCell className="font-medium capitalize">{alert.sensor_type}</TableCell>
      <TableCell>
        {parseFloat(String(alert.measured_value)).toFixed(1)} {alert.unit}
      </TableCell>
      <TableCell className="text-muted-foreground">
        {parseFloat(String(alert.threshold_value)).toFixed(1)} {alert.unit}
      </TableCell>
      <TableCell className="text-xs text-muted-foreground">
        {format(new Date(alert.created_at), "dd/MM HH:mm", { locale: es })}
      </TableCell>
      <TableCell>
        {alert.acknowledged ? (
          <span className="text-xs text-muted-foreground">Reconocida</span>
        ) : (
          <Button
            size="sm"
            variant="outline"
            className="h-7 text-xs"
            onClick={() => onAck?.(alert.alert_id)}
            disabled={acking}
          >
            Reconocer
          </Button>
        )}
      </TableCell>
    </TableRow>
  );
}
