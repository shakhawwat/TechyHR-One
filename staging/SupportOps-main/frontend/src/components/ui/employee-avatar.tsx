import React from "react";
import { cn } from "@/lib/utils";

export function EmployeeAvatar({
  initials,
  name,
  email,
  className,
}: {
  initials: string;
  name: React.ReactNode;
  email: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <div className="grid h-[34px] w-[34px] shrink-0 place-items-center rounded-[10px] bg-accent-soft font-[800] text-accent">
        {initials}
      </div>
      <div>
        <strong className="block text-[13px]">{name}</strong>
        <small className="text-[12px] text-muted">{email}</small>
      </div>
    </div>
  );
}
