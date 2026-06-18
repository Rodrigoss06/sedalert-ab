"use client";
import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { MessageCircle, X, Send, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useNLQuery } from "@/lib/hooks/use-nl-query";
import { useAppStore } from "@/lib/store";
import { cn } from "@/lib/utils";

interface Message {
  role: "user" | "assistant";
  content: string;
}

const EXAMPLES = [
  "¿Cuál es el pronóstico de sedimentación para los próximos 7 días?",
  "Clasifica la subcuenca Sumbay y recomienda intervenciones",
  "¿Cuántas alertas ROJO hubo en las últimas 48 horas?",
];

export function NLQueryDock() {
  const { nlDockOpen, setNlDockOpen } = useAppStore();
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const { mutate, isPending } = useNLQuery();

  const handleSend = () => {
    const q = question.trim();
    if (!q || isPending) return;
    const next: Message[] = [...messages, { role: "user", content: q }];
    setMessages(next);
    setQuestion("");
    mutate(
      { question: q },
      {
        onSuccess: (data) =>
          setMessages((m) => [...m, { role: "assistant", content: data.answer }]),
        onError: () =>
          setMessages((m) => [
            ...m,
            { role: "assistant", content: "Error al conectar con el sistema. Verifica que los servicios estén activos." },
          ]),
      }
    );
  };

  return (
    <>
      {/* FAB */}
      <Button
        size="icon"
        className="fixed bottom-6 right-6 h-12 w-12 rounded-full shadow-lg z-50"
        onClick={() => setNlDockOpen(!nlDockOpen)}
        aria-label="Consulta en lenguaje natural"
      >
        {nlDockOpen ? <X className="h-5 w-5" /> : <MessageCircle className="h-5 w-5" />}
      </Button>

      {/* Dock panel */}
      <AnimatePresence>
        {nlDockOpen && (
          <motion.div
            initial={{ opacity: 0, y: 20, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 20, scale: 0.95 }}
            transition={{ duration: 0.2 }}
            className="fixed bottom-24 right-6 z-50 w-80 sm:w-96"
          >
            <Card className="shadow-2xl border-primary/20">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm flex items-center gap-2">
                  <MessageCircle className="h-4 w-4 text-primary" />
                  Consulta en lenguaje natural (RF-11)
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <ScrollArea className="h-48">
                  {messages.length === 0 ? (
                    <div className="space-y-1">
                      <p className="text-xs text-muted-foreground mb-2">Ejemplos:</p>
                      {EXAMPLES.map((ex) => (
                        <button
                          key={ex}
                          className="block w-full text-left text-xs p-2 rounded hover:bg-muted transition-colors"
                          onClick={() => setQuestion(ex)}
                        >
                          {ex}
                        </button>
                      ))}
                    </div>
                  ) : (
                    <div className="space-y-3 pr-2">
                      {messages.map((m, i) => (
                        <div
                          key={i}
                          className={cn(
                            "rounded-lg px-3 py-2 text-xs max-w-[90%]",
                            m.role === "user"
                              ? "ml-auto bg-primary text-primary-foreground"
                              : "bg-muted text-foreground"
                          )}
                        >
                          {m.content}
                        </div>
                      ))}
                      {isPending && (
                        <div className="flex items-center gap-2 text-xs text-muted-foreground">
                          <Loader2 className="h-3 w-3 animate-spin" />
                          Consultando...
                        </div>
                      )}
                    </div>
                  )}
                </ScrollArea>

                <div className="flex gap-2">
                  <Textarea
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    placeholder="¿Qué quieres saber?"
                    className="min-h-0 h-10 resize-none text-xs"
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        handleSend();
                      }
                    }}
                  />
                  <Button size="icon" className="h-10 w-10 shrink-0" onClick={handleSend} disabled={isPending || !question.trim()}>
                    {isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                  </Button>
                </div>
              </CardContent>
            </Card>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
