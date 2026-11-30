"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { getPlatformOverview } from "@/lib/api/platform";


function MetricCard({ label, value }: { label: string; value: number }) {
  return (
    <div className="panel p-5">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-2 text-3xl font-black">{value.toLocaleString()}</p>
    </div>
  );
}


export default function PlatformOverviewPage() {
  const overview = useQuery({
    queryKey: ["platform", "overview"],
    queryFn: getPlatformOverview,
    retry: false,
  });

  return (
    <section>
      <p className="eyebrow">Internal control plane</p>
      <div className="mt-2 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-3xl font-black">SupportOps Platform Console</h1>
          <p className="mt-2 max-w-2xl text-sm text-muted">
            Read-only tenant metadata and aggregate operations visibility for
            SupportOps internal operators.
          </p>
        </div>
        <Link className="button-primary" href="/platform/companies">
          View companies
        </Link>
      </div>

      {overview.isLoading ? (
        <div className="mt-6 panel p-5 text-sm text-muted">Loading platform overview…</div>
      ) : overview.isError ? (
        <div className="mt-6 panel p-5 text-sm text-red-600">Unable to load platform overview.</div>
      ) : overview.data ? (
        <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard label="Companies" value={overview.data.tenant_count} />
          <MetricCard label="Active companies" value={overview.data.active_tenant_count} />
          <MetricCard label="Users / memberships" value={overview.data.membership_count} />
          <MetricCard label="Open tickets" value={overview.data.open_ticket_count} />
          <MetricCard label="Customers" value={overview.data.customer_count} />
          <MetricCard label="Support agents" value={overview.data.support_agent_count} />
          <MetricCard label="Total tickets" value={overview.data.ticket_count} />
          <MetricCard label="Inactive companies" value={overview.data.inactive_tenant_count} />
        </div>
      ) : null}
    </section>
  );
}
