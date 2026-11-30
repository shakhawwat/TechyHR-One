import React from "react";
import { cn } from "@/lib/utils";

export function CapacityBar({
  percentage,
  className,
}: {
  percentage: number;
  className?: string;
}) {
  const isDanger = percentage > 85;
  const isWarning = percentage > 75 && !isDanger;

  return (
    <div
      className={cn(
        "h-[10px] w-full overflow-hidden rounded-full bg-[#edf2f0]",
        className,
      )}
    >
      <span
        className={cn(
          "block h-full rounded-inherit",
          isDanger
            ? "bg-gradient-to-r from-[#d14c5d] to-[#ef8995]"
            : isWarning
              ? "bg-gradient-to-r from-[#e6a51a] to-[#f0ca61]"
              : "bg-gradient-to-r from-accent to-accent-strong",
        )}
        style={{ width: `${Math.min(Math.max(percentage, 0), 100)}%` }}
      />
    </div>
  );
}
