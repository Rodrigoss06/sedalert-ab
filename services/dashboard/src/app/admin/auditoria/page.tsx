import { ClipboardList, ExternalLink } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const LINKS = [
  { label: "MLflow — Experimentos y modelos",        href: "http://localhost:5000",  desc: "RF-19 · Tracking de modelos A y B" },
  { label: "Grafana — Observabilidad del sistema",   href: "http://localhost:3000",  desc: "Prometheus + PostgreSQL datasources" },
  { label: "Prometheus — Métricas de servicios",     href: "http://localhost:9090",  desc: "Health checks y throughput de APIs" },
  { label: "Mailpit — Emails de alertas (dev)",      href: "http://localhost:8025",  desc: "Captura emails SMTP sin envío real" },
  { label: "ntfy — Notificaciones push",             href: "http://localhost:8082",  desc: "Topic: sedalert-alerts · RN-02" },
];

export default function AuditoriaAdmin() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <ClipboardList className="h-6 w-6 text-muted-foreground" />
          Auditoría y Logs
        </h1>
        <p className="text-sm text-muted-foreground">
          RNF-06 · Trazabilidad completa: datos, predicciones, versiones de modelo
        </p>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {LINKS.map((l) => (
          <Card key={l.href} className="hover:border-primary/50 transition-colors">
            <CardHeader className="pb-1">
              <CardTitle className="text-sm flex items-center gap-2">
                {l.label}
                <ExternalLink className="h-3 w-3 text-muted-foreground" />
              </CardTitle>
            </CardHeader>
            <CardContent className="flex items-center justify-between">
              <p className="text-xs text-muted-foreground">{l.desc}</p>
              <a
                href={l.href}
                target="_blank"
                rel="noopener noreferrer"
                className="text-xs text-primary underline"
              >
                Abrir
              </a>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
