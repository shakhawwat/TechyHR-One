"use client";

import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { humanize } from "@/lib/utils";

const colors = ["#6D28D9", "#4F46E5", "#2563EB", "#71717A", "#D97706", "#DC2626"];

export function DistributionChart({
  data,
  title,
  kind = "bar",
  compact = false,
}: {
  data: Record<string, number>;
  title: string;
  kind?: "bar" | "pie";
  compact?: boolean;
}) {
  const rows = Object.entries(data).map(([name, value]) => ({ name: humanize(name), value }));
  const heightClass = compact ? "h-44" : "h-56";

  return (
    <section className="rounded-[14px] border border-border bg-surface p-4">
      <h2 className="text-[13px] font-bold tracking-[-0.01em]">{title}</h2>
      <div className={`mt-3 ${heightClass}`}>
        <ResponsiveContainer width="100%" height="100%">
          {kind === "pie" ? (
            <PieChart>
              <Pie
                data={rows}
                dataKey="value"
                nameKey="name"
                innerRadius={compact ? 36 : 44}
                outerRadius={compact ? 58 : 72}
                paddingAngle={2}
              >
                {rows.map((row, index) => (
                  <Cell key={row.name} fill={colors[index % colors.length]} />
                ))}
              </Pie>
              <Tooltip />
            </PieChart>
          ) : (
            <BarChart data={rows} margin={{ left: -20, right: 4, top: 4, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
              <XAxis dataKey="name" tick={{ fontSize: 10, fill: "var(--muted)" }} tickLine={false} axisLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: "var(--muted)" }} tickLine={false} axisLine={false} />
              <Tooltip cursor={{ fill: "var(--surface-2)" }} />
              <Bar dataKey="value" fill="var(--accent)" radius={[5, 5, 0, 0]} />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    </section>
  );
}

export function TrendChart({
  data,
  title,
  compact = false,
}: {
  data: Array<Record<string, unknown>>;
  title: string;
  compact?: boolean;
}) {
  const rows = (data || []).map((row) => ({
    date: String(row.date ?? row.day ?? row.created_at ?? ""),
    value: Number(row.count ?? row.value ?? row.total ?? 0),
  }));

  const hasData = rows.length > 0 && rows.some((row) => row.value > 0 || Boolean(row.date));
  const heightClass = compact ? "h-44" : "h-56";

  return (
    <section className="rounded-[14px] border border-border bg-surface p-4">
      <h2 className="text-[13px] font-bold tracking-[-0.01em]">{title}</h2>
      <div className={`mt-3 ${heightClass}`}>
        {!hasData ? (
          <div className="flex h-full items-center justify-center rounded-[10px] border border-dashed border-border bg-surface-2 p-5 text-center text-[11px] text-muted" data-testid="trend-chart-empty-state">
            No trend data is available for this period.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={rows} margin={{ left: -20, right: 8, top: 4, bottom: 0 }}>
              <defs>
                <linearGradient id="supgentTrendFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="var(--accent)" stopOpacity={0.28} />
                  <stop offset="95%" stopColor="var(--accent)" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
              <XAxis dataKey="date" tick={{ fontSize: 10, fill: "var(--muted)" }} tickLine={false} axisLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: "var(--muted)" }} tickLine={false} axisLine={false} />
              <Tooltip />
              <Area type="monotone" dataKey="value" stroke="var(--accent)" fill="url(#supgentTrendFill)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
