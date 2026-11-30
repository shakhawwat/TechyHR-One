import { Suspense } from "react";

export default function InvitationAcceptanceLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <Suspense
      fallback={(
        <main className="grid min-h-screen place-items-center p-6">
          <div className="w-full max-w-md rounded-2xl border border-border bg-surface p-7 shadow-xs">
            <p className="eyebrow">Staff invitation</p>
            <h1 className="mt-2 text-2xl font-extrabold">Preparing invitation…</h1>
            <p className="mt-3 text-sm text-muted">Loading the secure invitation flow.</p>
          </div>
        </main>
      )}
    >
      {children}
    </Suspense>
  );
}
