import React from "react";
import { cn } from "@/lib/utils";
import { CapacityBar } from "./capacity-bar";

export function QueueCard({
  name,
  description,
  active,
  waiting,
  agents,
  capacityPercentage,
  enabled = true,
  onToggle,
  className,
}: {
  name: string;
  description: string;
  active: number;
  waiting: number;
  agents: number;
  capacityPercentage: number;
  enabled?: boolean;
  onToggle?: () => void;
  className?: string;
}) {
  return (
    <article
      className={cn(
        "rounded-2xl border border-border bg-gradient-to-b from-[#ffffff] to-[#fbfdfc] p-4",
        className,
      )}
    >
      <div className="flex items-start justify-between gap-2.5">
        <div>
          <h4 className="mb-1 text-[14px] font-bold">{name}</h4>
          <p className="text-[12px] text-muted">{description}</p>
        </div>
        {onToggle && (
          <button
            onClick={onToggle}
            className={cn(
              "relative h-[24px] w-[42px] shrink-0 rounded-full border-0 p-[3px] transition-colors duration-200",
              enabled ? "bg-accent" : "bg-[#cfdad6]",
            )}
            aria-label={`Toggle ${name}`}
          >
            <span
              className={cn(
                "block h-[18px] w-[18px] rounded-full bg-white shadow-[var(--shadow-xs)] transition-transform duration-200",
                enabled ? "translate-x-[18px]" : "translate-x-0",
              )}
            />
          </button>
        )}
      </div>

      <div className="mt-4 grid grid-cols-3 gap-2">
        <div className="rounded-xl bg-surface-2 p-2.5">
          <span className="block text-[10px] uppercase tracking-wider text-muted">
            Active
          </span>
          <strong className="mt-1 block text-[16px]">{active}</strong>
        </div>
        <div className="rounded-xl bg-surface-2 p-2.5">
          <span className="block text-[10px] uppercase tracking-wider text-muted">
            Waiting
          </span>
          <strong className="mt-1 block text-[16px]">{waiting}</strong>
        </div>
        <div className="rounded-xl bg-surface-2 p-2.5">
          <span className="block text-[10px] uppercase tracking-wider text-muted">
            Agents
          </span>
          <strong className="mt-1 block text-[16px]">{agents}</strong>
        </div>
      </div>

      <div className="mt-[14px]">
        <div className="mb-2 flex justify-between text-[12px]">
          <span>Capacity pressure</span>
          <strong className="text-[13px]">{capacityPercentage}%</strong>
        </div>
        <CapacityBar percentage={capacityPercentage} />
      </div>
    </article>
  );
}
