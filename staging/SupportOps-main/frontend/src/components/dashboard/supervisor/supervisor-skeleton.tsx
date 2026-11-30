"use client";

export function SupervisorSkeleton() {
  return (
    <div className="space-y-5" aria-label="Loading supervisor dashboard">
      <div className="panel p-5">
        <div className="h-4 w-36 animate-pulse rounded bg-[var(--surface-2)]" />
        <div className="mt-4 h-8 w-72 animate-pulse rounded bg-[var(--surface-2)]" />
        <div className="mt-3 h-4 w-96 max-w-full animate-pulse rounded bg-[var(--surface-2)]" />
      </div>
      <div className="grid gap-3 md:grid-cols-5">
        {Array.from({ length: 5 }).map((_, index) => (
          <div key={index} className="panel p-4">
            <div className="h-3 w-24 animate-pulse rounded bg-[var(--surface-2)]" />
            <div className="mt-4 h-7 w-14 animate-pulse rounded bg-[var(--surface-2)]" />
          </div>
        ))}
      </div>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.1fr)_minmax(22rem,.9fr)]">
        <div className="panel h-72 animate-pulse" />
        <div className="panel h-72 animate-pulse" />
      </div>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.25fr)_minmax(22rem,.75fr)]">
        <div className="panel h-80 animate-pulse" />
        <div className="panel h-80 animate-pulse" />
      </div>
    </div>
  );
}
