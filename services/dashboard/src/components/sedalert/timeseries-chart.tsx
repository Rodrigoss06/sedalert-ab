"use client";
import {
  AreaChart, Area, LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, ReferenceLine, Legend,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface TimeseriesChartProps {
  title: string;
  data: Record<string, unknown>[];
  dataKey: string;
  unit?: string;
  color?: string;
  /* Optional band (p10/p90) */
  bandKeys?: { low: string; high: string };
  /* Optional threshold line */
  threshold?: { value: number; label: string; color?: string };
  height?: number;
}

export function TimeseriesChart({
  title,
  data,
  dataKey,
  unit = "",
  color = "var(--agua)",
  bandKeys,
  threshold,
  height = 240,
}: TimeseriesChartProps) {
  const formatTick = (v: unknown) =>
    typeof v === "string" ? v.slice(5, 10) : String(v);

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium">{title}</CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={height}>
          {bandKeys ? (
            <AreaChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="date" tickFormatter={formatTick} tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 10 }} unit={unit} />
              <Tooltip
                formatter={(v: unknown) => [`${v} ${unit}`, ""]}
                contentStyle={{ background: "var(--card)", border: "1px solid var(--border)", fontSize: 12 }}
              />
              <Legend wrapperStyle={{ fontSize: 10 }} />
              <Area type="monotone" dataKey={bandKeys.high} stackId="band" stroke="transparent" fill={color} fillOpacity={0.15} name="p90" />
              <Area type="monotone" dataKey={bandKeys.low} stackId="band" stroke="transparent" fill="var(--background)" fillOpacity={1} name="p10" />
              <Area type="monotone" dataKey={dataKey} stroke={color} fill={color} fillOpacity={0.3} name="p50" strokeWidth={2} />
              {threshold && (
                <ReferenceLine
                  y={threshold.value}
                  stroke={threshold.color ?? "var(--alert-rojo)"}
                  strokeDasharray="4 4"
                  label={{ value: threshold.label, position: "insideTopRight", fontSize: 10, fill: threshold.color ?? "var(--alert-rojo)" }}
                />
              )}
            </AreaChart>
          ) : (
            <LineChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="date" tickFormatter={formatTick} tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 10 }} unit={unit} />
              <Tooltip
                formatter={(v: unknown) => [`${v} ${unit}`, ""]}
                contentStyle={{ background: "var(--card)", border: "1px solid var(--border)", fontSize: 12 }}
              />
              <Line type="monotone" dataKey={dataKey} stroke={color} strokeWidth={2} dot={false} />
              {threshold && (
                <ReferenceLine
                  y={threshold.value}
                  stroke={threshold.color ?? "var(--alert-rojo)"}
                  strokeDasharray="4 4"
                  label={{ value: threshold.label, position: "insideTopRight", fontSize: 10, fill: threshold.color ?? "var(--alert-rojo)" }}
                />
              )}
            </LineChart>
          )}
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
