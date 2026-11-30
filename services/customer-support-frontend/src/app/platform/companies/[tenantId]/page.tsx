"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { getPlatformTenantDetail } from "@/lib/api/platform";


function DetailMetric({ label, value }: { label: string; value: number }) {
  return (
    <div className="panel p-5">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-2 text-2xl font-black">{value.toLocaleString()}</p>
    </div>
  );
}


export default function PlatformCompanyDetailPage() {
  const params = useParams<{ tenantId: string }>();
  const tenantId = params.tenantId;
  const detail = useQuery({
    queryKey: ["platform", "tenant", tenantId],
    queryFn: () => getPlatformTenantDetail(tenantId),
    enabled: Boolean(tenantId),
    retry: false,
  });

  return (
    <section>
      <Link className="text-sm text-muted underline" href="/platform/companies">
        Back to companies
      </Link>
      {detail.isLoading ? (
        <div className="mt-6 panel p-5 text-sm text-muted">Loading company detail…</div>
      ) : detail.isError ? (
        <div className="mt-6 panel p-5 text-sm text-red-600">Unable to load company detail.</div>
      ) : detail.data ? (
        <>
          <p className="eyebrow mt-6">Company overview</p>
          <h1 className="mt-2 text-3xl font-black">{detail.data.name}</h1>
          <p className="mt-1 text-sm text-muted">
            {detail.data.slug} · {detail.data.status}
          </p>
          <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <DetailMetric label="Memberships" value={detail.data.membership_count} />
            <DetailMetric label="Administrators" value={detail.data.administrator_count} />
            <DetailMetric label="Supervisors" value={detail.data.supervisor_count} />
            <DetailMetric label="Support agents" value={detail.data.support_agent_count} />
            <DetailMetric label="Customers" value={detail.data.customer_count} />
            <DetailMetric label="Queues" value={detail.data.support_queue_count} />
            <DetailMetric label="Open tickets" value={detail.data.open_ticket_count} />
            <DetailMetric label="Agent runs" value={detail.data.agent_run_count} />
          </div>
        </>
      ) : null}
    </section>
  );
}
