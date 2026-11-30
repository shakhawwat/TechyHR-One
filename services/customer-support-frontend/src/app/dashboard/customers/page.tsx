"use client";

import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { apiRequest } from "@/lib/api/client";
import { formatDate } from "@/lib/utils";

interface Customer {
  id: string;
  first_name: string | null;
  last_name: string | null;
  display_name: string | null;
  email: string | null;
  phone: string | null;
  created_at: string;
}

export default function CustomersPage() {
  const customers = useQuery({
    queryKey: ["customers-list"],
    queryFn: () => apiRequest<Customer[]>("/customers"),
    staleTime: 15_000,
  });

  return (
    <>
      <PageHeader
        eyebrow="Customer Management"
        title="Customers"
        description="Unified cross-channel customer identities, contact details, linked orders, and conversation histories."
        onRefresh={() => customers.refetch()}
      />

      {customers.isLoading && <LoadingSkeleton />}
      {customers.isError && <ErrorState title="Failed to load customers" detail="Could not retrieve customer list." />}

      {customers.data && customers.data.length === 0 && (
        <EmptyState title="No customers found" detail="Customers interacting via WhatsApp, Messenger, Instagram, or stores will appear here." />
      )}

      {customers.data && customers.data.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-[var(--border)] bg-[var(--surface)]">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--border)] bg-[var(--surface-2)] text-muted uppercase">
              <tr>
                <th className="p-3">Customer Name</th>
                <th className="p-3">Email</th>
                <th className="p-3">Phone</th>
                <th className="p-3">Customer ID</th>
                <th className="p-3">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)] font-medium">
              {customers.data.map((c) => (
                <tr key={c.id} className="hover:bg-white/[0.02]">
                  <td className="p-3 font-bold text-foreground">
                    {c.display_name || `${c.first_name || ""} ${c.last_name || ""}`.trim() || "Customer"}
                  </td>
                  <td className="p-3 text-muted">{c.email || "—"}</td>
                  <td className="p-3 font-mono">{c.phone || "—"}</td>
                  <td className="p-3 font-mono text-[10px] text-muted">{c.id}</td>
                  <td className="p-3 text-muted">{formatDate(c.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
