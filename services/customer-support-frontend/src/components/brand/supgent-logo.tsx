import React from "react";
import Image from "next/image";
import { cn } from "@/lib/utils";

export function SupGentLogo({
  compact = false,
  className,
  markClassName,
}: {
  compact?: boolean;
  className?: string;
  markClassName?: string;
}) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <Image
        src="/Logo.svg"
        alt="SupGent"
        width={64}
        height={64}
        className={cn("h-8 w-8 shrink-0 object-contain", markClassName)}
      />
      {!compact && (
        <span className="text-[17px] font-extrabold tracking-[-0.03em] text-current">
          Sup<span className="text-accent">Gent</span>
        </span>
      )}
    </div>
  );
}
