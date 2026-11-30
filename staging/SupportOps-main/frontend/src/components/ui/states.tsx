"use client";

import { AlertTriangle, DatabaseZap, Inbox, RefreshCw, ShieldX } from "lucide-react";

export function LoadingSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-3" aria-label="Loading">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="h-16 animate-pulse rounded-xl bg-[var(--surface-2)]" />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  detail,
  action,
}: {
  title: string;
  detail: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="panel grid min-h-40 place-items-center p-6 text-center">
      <div>
        <Inbox className="mx-auto mb-3 text-muted" />
        <h2 className="font-bold">{title}</h2>
        <p className="mx-auto mt-2 max-w-lg text-sm text-muted">{detail}</p>
        {action ? <div className="mt-4 flex justify-center">{action}</div> : null}
      </div>
    </div>
  );
}

export function ErrorState({ title = "Unable to load data", detail, retry }: { title?: string; detail?: string; retry?: () => void }) {
  return (
    <div className="panel border-[color-mix(in_srgb,var(--danger)_35%,var(--border))] p-6">
      <AlertTriangle className="mb-3 text-[var(--danger)]" />
      <h2 className="font-bold">{title}</h2>
      <p className="mt-1 text-sm text-muted">{detail ?? "The API did not return this section. Other sections remain available."}</p>
      {retry && <button className="button-secondary mt-4" onClick={retry}><RefreshCw size={15} /> Retry</button>}
    </div>
  );
}

export function ContractGap({ children }: { children: React.ReactNode }) {
  return (
    <div className="panel border-dashed p-5">
      <DatabaseZap className="mb-3 text-[var(--warning)]" />
      <p className="font-semibold">Backend read contract unavailable</p>
      <p className="mt-1 text-sm text-muted">{children}</p>
    </div>
  );
}

export function ForbiddenState() {
  return (
    <div className="grid min-h-screen place-items-center p-6 text-center">
      <div>
        <ShieldX className="mx-auto mb-4 text-[var(--danger)]" size={38} />
        <h1 className="text-2xl font-extrabold">Internal access required</h1>
        <p className="mt-2 max-w-md text-muted">This operations console is restricted to support staff, supervisors, and administrators.</p>
      </div>
    </div>
  );
}
