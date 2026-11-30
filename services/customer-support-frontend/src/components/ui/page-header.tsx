"use client";

import { RefreshCw } from "lucide-react";

export function PageHeader({
  eyebrow,
  title,
  description,
  onRefresh,
  actions,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  onRefresh?: () => void;
  actions?: React.ReactNode;
}) {
  return (
    <header className="panel mb-5 flex flex-col justify-between gap-3 p-4 sm:p-5 md:flex-row md:items-center">
      <div className="space-y-1">
        {eyebrow && <p className="eyebrow text-[10px] font-bold tracking-wider uppercase text-accent">{eyebrow}</p>}
        <h1 className="text-xl font-bold tracking-tight text-foreground">{title}</h1>
        {description && <p className="text-xs text-muted max-w-2xl">{description}</p>}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2 md:mt-0">
        {onRefresh && (
          <button 
            className="button-secondary text-xs py-1.5 px-3 flex items-center gap-2 rounded-lg" 
            onClick={onRefresh}
            aria-label="Refresh page data"
          >
            <RefreshCw size={13} /> 
            Refresh
          </button>
        )}
        {actions}
      </div>
    </header>
  );
}
