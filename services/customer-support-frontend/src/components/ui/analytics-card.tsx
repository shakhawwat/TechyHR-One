import React from "react";
import { cn } from "@/lib/utils";

export function AnalyticsCard({
  title,
  value,
  trend,
  className,
}: {
  title: string;
  value: React.ReactNode;
  trend?: string;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-[15px] border border-border bg-surface-2 p-4",
        className,
      )}
    >
      <span className="text-[11px] text-muted">{title}</span>
      <strong className="my-[7px] block text-[24px] font-bold leading-none">
        {value}
      </strong>
      {trend && (
        <small className="font-bold text-accent">{trend}</small>
      )}
    </div>
  );
}
