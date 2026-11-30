import React from "react";
import { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export function MetricCard({
  label,
  value,
  sub,
  detail,
  icon: Icon,
  tone,
}: {
  label: string;
  value: React.ReactNode;
  sub?: string;
  detail?: string;
  icon?: LucideIcon | string;
  tone?: "good" | "warn" | "danger" | "default";
}) {
  const displaySub = sub || detail;
  const toneBg = {
    good: "bg-accent-soft text-accent",
    warn: "bg-warning-soft text-warning",
    danger: "bg-danger-soft text-danger",
    default: "bg-accent-soft text-accent",
  }[tone || "default"];

  return (
    <article className="flex min-h-[118px] flex-col justify-between rounded-[14px] border border-border bg-surface p-4 shadow-[var(--shadow-xs)]">
      <div className="flex justify-between gap-3">
        <div>
          <div className="text-[11px] font-[800] uppercase tracking-[.08em] text-muted">
            {label}
          </div>
          <div className={cn("mt-3 text-[28px] font-[850] tracking-[-.04em] text-foreground", tone === "warn" && "text-warning", tone === "danger" && "text-danger")}>
            {value}
          </div>
        </div>
        {Icon && (
          <div className={cn("grid h-[38px] w-[38px] place-items-center rounded-xl", toneBg)}>
            {typeof Icon === "string" ? Icon : <Icon className="h-5 w-5" />}
          </div>
        )}
      </div>
      {displaySub && <div className="text-[12px] text-muted">{displaySub}</div>}
    </article>
  );
}

export function MetricGrid({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {children}
    </div>
  );
}
