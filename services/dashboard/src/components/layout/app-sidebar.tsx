"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard, Map, Target, TrendingUp,
  Droplets, Activity, BookOpen, Bell, Sliders, ClipboardList, Settings,
} from "lucide-react";
import {
  Sidebar, SidebarContent, SidebarFooter, SidebarGroup, SidebarGroupContent,
  SidebarGroupLabel, SidebarHeader, SidebarMenu, SidebarMenuButton, SidebarMenuItem,
} from "@/components/ui/sidebar";

const mainNav = [
  { href: "/",            label: "Centro de Operaciones", icon: LayoutDashboard },
  { href: "/territorio",  label: "Análisis Territorial",  icon: Map            },
  { href: "/plan",        label: "Plan de Acción",        icon: Target         },
  { href: "/estrategico", label: "Visión Estratégica",    icon: TrendingUp     },
];

const adminNav = [
  { href: "/admin/sensores",  label: "Sensores",  icon: Activity     },
  { href: "/admin/alertas",   label: "Alertas",   icon: Bell         },
  { href: "/admin/catalogo",  label: "Catálogo",  icon: BookOpen     },
  { href: "/admin/umbrales",  label: "Umbrales",  icon: Sliders      },
  { href: "/admin/auditoria", label: "Auditoría", icon: ClipboardList},
];

export function AppSidebar() {
  const pathname = usePathname();

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg" render={<Link href="/" />}>
              <div className="flex aspect-square h-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                <Droplets className="h-4 w-4" />
              </div>
              <div className="leading-none">
                <span className="font-bold text-sm">SedAlert-AB</span>
                <span className="block text-[10px] text-muted-foreground">Aguada Blanca · Cuenca Chili</span>
              </div>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>Navegación principal</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {mainNav.map(({ href, label, icon: Icon }) => (
                <SidebarMenuItem key={href}>
                  <SidebarMenuButton
                    render={<Link href={href} />}
                    isActive={href === "/" ? pathname === "/" : pathname.startsWith(href)}
                    tooltip={label}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{label}</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter>
        <SidebarGroup>
          <SidebarGroupLabel>
            <Settings className="h-3 w-3 mr-1 inline" />
            Configuración
          </SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {adminNav.map(({ href, label, icon: Icon }) => (
                <SidebarMenuItem key={href}>
                  <SidebarMenuButton
                    render={<Link href={href} />}
                    isActive={pathname.startsWith(href)}
                    tooltip={label}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{label}</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarFooter>
    </Sidebar>
  );
}
