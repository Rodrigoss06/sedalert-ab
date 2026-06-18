import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { ThemeProvider } from "next-themes";
import { SidebarProvider } from "@/components/ui/sidebar";
import { AppSidebar } from "@/components/layout/app-sidebar";
import { AppHeader } from "@/components/layout/app-header";
import { NLQueryDock } from "@/components/sedalert/nl-query-dock";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Providers } from "./providers";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "SedAlert-AB · Sistema de Alerta Temprana",
  description:
    "Sistema Inteligente de Alerta Temprana para la Sedimentación del Embalse Aguada Blanca — Cuenca Quilca-Chili, Arequipa, Perú.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" suppressHydrationWarning className={inter.variable}>
      <body>
        <ThemeProvider attribute="class" defaultTheme="dark" enableSystem disableTransitionOnChange>
          <Providers>
            <TooltipProvider>
              <SidebarProvider>
                <div className="flex min-h-screen w-full">
                  <AppSidebar />
                  <div className="flex flex-1 flex-col min-h-screen w-0">
                    <AppHeader />
                    <main className="flex-1 p-4 md:p-6 overflow-auto">
                      {children}
                    </main>
                  </div>
                </div>
                <NLQueryDock />
              </SidebarProvider>
            </TooltipProvider>
          </Providers>
        </ThemeProvider>
      </body>
    </html>
  );
}
