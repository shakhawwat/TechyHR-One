import React from "react";
import { cn } from "@/lib/utils";

type StatusVariant = "default" | "blue" | "warning" | "danger" | "gray";

export function StatusBadge({
  children,
  variant = "default",
  showDot = false,
  className,
  value,
}: {
  children?: React.ReactNode;
  variant?: StatusVariant;
  showDot?: boolean;
  className?: string;
  value?: string;
}) {
  const variants: Record<string, string> = {
    default: "bg-accent-soft text-accent",
    blue: "bg-info-soft text-info",
    warning: "bg-warning-soft text-warning",
    danger: "bg-danger-soft text-danger",
    gray: "bg-[#eef2f0] text-[#64736d]",
  };

  // Map values to variants if value is provided
  let mappedVariant = variant;
  if (value) {
    if (["in_progress", "assigned", "triaged"].includes(value)) mappedVariant = "blue";
    if (["waiting_for_approval", "waiting_for_customer"].includes(value)) mappedVariant = "warning";
    if (["resolved", "closed", "final"].includes(value)) mappedVariant = "gray";
  }

  const displayLabel = children || (value ? value.replace(/_/g, " ") : "");

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-[9px] py-[6px] text-[11px] font-[700] capitalize",
        variants[mappedVariant] || variants.default,
        className,
      )}
    >
      {showDot && (
        <span className="h-[7px] w-[7px] rounded-full bg-current" />
      )}
      {displayLabel}
    </span>
  );
}

export function ApprovalBadge({ value }: { value?: string | null }) {
  let variant: StatusVariant = "default";
  if (value === "pending") variant = "warning";
  if (value === "approved") variant = "default";
  if (value === "rejected") variant = "danger";

  return <StatusBadge value={value || ""} variant={variant} />;
}

export function PriorityBadge({ value }: { value?: string | null }) {
  let variant: StatusVariant = "default";
  if (value === "urgent") variant = "danger";
  if (value === "high") variant = "warning";
  if (value === "low") variant = "gray";

  return <StatusBadge value={value || ""} variant={variant} />;
}

export function RiskBadge({ value }: { value?: string | null }) {
  let variant: StatusVariant = "default";
  if (value === "high") variant = "danger";
  if (value === "medium") variant = "warning";
  if (value === "low") variant = "gray";

  return <StatusBadge value={value || ""} variant={variant} />;
}
