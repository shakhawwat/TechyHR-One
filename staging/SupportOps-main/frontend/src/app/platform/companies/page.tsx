"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { listPlatformTenants } from "@/lib/api/platform";


export default function PlatformCompaniesPage() {
  const tenants = useQuery({
    queryKey: ["platform", "tenants", 1],
    queryFn: () => listPlatformTenants({ page: 1, page_size: 50 }),
    retry: false,
  });

  return (
    <section>
      <p className="eyebrow">Companies</p>
      <h1 className="mt-2 text-3xl font-black">Tenant companies</h1>
      <p className="mt-2 max-w-2xl text-sm text-muted">
        Platform-safe summaries only. Raw conversations, attachments, and
        ticket content are intentionally excluded.
      </p>

      {tenants.isLoading ? (
        <div className="mt-6 panel p-5 text-sm text-muted">Loading companies…</div>
      ) : tenants.isError ? (
        <div className="mt-6 panel p-5 text-sm text-red-600">Unable to load companies.</div>
      ) : !tenants.data?.items.length ? (
        <div className="mt-6 panel p-5 text-sm text-muted">No companies found.</div>
      ) : (
        <div className="mt-6 overflow-hidden rounded-2xl border border-border bg-surface">
          <table className="w-full text-left text-sm">
            <thead className="bg-[var(--surface-2)] text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="p-4">Company</th>
                <th className="p-4">Status</th>
                <th className="p-4">Users</th>
                <th className="p-4">Agents</th>
                <th className="p-4">Open tickets</th>
              </tr>
            </thead>
            <tbody>
              {tenants.data.items.map((tenant) => (
                <tr key={tenant.id} className="border-t border-border">
                  <td className="p-4">
                    <Link className="font-bold underline-offset-4 hover:underline" href={`/platform/companies/${tenant.id}`}>
                      {tenant.name}
                    </Link>
                    <p className="text-xs text-muted">{tenant.slug}</p>
                  </td>
                  <td className="p-4 capitalize">{tenant.status}</td>
                  <td className="p-4">{tenant.membership_count}</td>
                  <td className="p-4">{tenant.support_agent_count}</td>
                  <td className="p-4">{tenant.open_ticket_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
