"use client";
import { SidebarTrigger } from "@/components/ui/sidebar";
import { Separator } from "@/components/ui/separator";
import { Button } from "@/components/ui/button";
import { Moon, Sun, RefreshCw } from "lucide-react";
import { useTheme } from "next-themes";
import { useHealth } from "@/lib/hooks/use-readings";
import { ReservoirStatusBadge } from "@/components/sedalert/reservoir-status-badge";
import { format } from "date-fns";
import { es } from "date-fns/locale";
import type { AlertLevel } from "@/types";
import { BreadcrumbNav } from "./breadcrumb-nav";

export function AppHeader() {
  const { setTheme, resolvedTheme } = useTheme();
  const { data: health, dataUpdatedAt, refetch, isFetching } = useHealth();

  const lastUpdate = dataUpdatedAt
    ? format(new Date(dataUpdatedAt), "HH:mm:ss", { locale: es })
    : "--:--:--";

  /* Derive global alert level from health data — simplified: use readings_last_hour as proxy */
  const globalLevel: AlertLevel = "VERDE"; // Will be overridden per-page via Zustand if needed

  return (
    <header className="flex h-14 items-center gap-2 border-b px-4 bg-background/95 backdrop-blur sticky top-0 z-40">
      <SidebarTrigger className="-ml-1" />
      <Separator orientation="vertical" className="h-4" />
      <BreadcrumbNav />

      <div className="ml-auto flex items-center gap-2">
        <ReservoirStatusBadge pct={68} alertLevel={globalLevel} className="hidden sm:inline-flex" />

        <span className="hidden sm:block text-xs text-muted-foreground">
          Upd: {lastUpdate}
          {health && (
            <span className="ml-1 text-muted-foreground/60">
              · {health.readings_last_hour} lect/h
            </span>
          )}
        </span>

        <Button
          size="icon"
          variant="ghost"
          className="h-8 w-8"
          onClick={() => refetch()}
          disabled={isFetching}
          aria-label="Refrescar"
        >
          <RefreshCw className={cn("h-4 w-4", isFetching && "animate-spin")} />
        </Button>

        <Button
          size="icon"
          variant="ghost"
          className="h-8 w-8"
          onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
          aria-label="Toggle theme"
        >
          <Sun className="h-4 w-4 rotate-0 scale-100 transition-transform dark:-rotate-90 dark:scale-0" />
          <Moon className="absolute h-4 w-4 rotate-90 scale-0 transition-transform dark:rotate-0 dark:scale-100" />
        </Button>
      </div>
    </header>
  );
}

function cn(...args: (string | boolean | undefined)[]) {
  return args.filter(Boolean).join(" ");
}
