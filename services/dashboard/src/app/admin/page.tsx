import Link from "next/link";
import { Activity, Bell, BookOpen, Sliders, ClipboardList, ArrowRight } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const sections = [
  { href: "/admin/sensores",  label: "Sensores",   desc: "Estado y uptime de nodos IoT",              icon: Activity     },
  { href: "/admin/alertas",   label: "Alertas",    desc: "Historial completo · RN-05",                icon: Bell         },
  { href: "/admin/catalogo",  label: "Catálogo",   desc: "CRUD solutions_catalog · RF-21",            icon: BookOpen     },
  { href: "/admin/umbrales",  label: "Umbrales",   desc: "Configurar thresholds por variable · RF-17",icon: Sliders      },
  { href: "/admin/auditoria", label: "Auditoría",  desc: "Logs de datos y versiones de modelos",      icon: ClipboardList},
];

export default function AdminIndex() {
  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-bold">Configuración</h1>
        <p className="text-sm text-muted-foreground">Administración del sistema SedAlert-AB</p>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {sections.map(({ href, label, desc, icon: Icon }) => (
          <Card key={href} className="hover:border-primary/50 transition-colors">
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-base">
                <Icon className="h-4 w-4 text-primary" />
                {label}
              </CardTitle>
            </CardHeader>
            <CardContent className="flex items-center justify-between">
              <p className="text-xs text-muted-foreground">{desc}</p>
              <Link href={href} className="text-xs text-primary flex items-center gap-1">
                Abrir <ArrowRight className="h-3 w-3" />
              </Link>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
