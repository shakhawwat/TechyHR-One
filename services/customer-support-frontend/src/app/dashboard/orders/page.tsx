"use client";

import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { formatDate } from "@/lib/utils";

interface Order {
  id: string;
  order_number: string;
  external_order_id: string | null;
  status: string;
  financial_status: string | null;
  fulfillment_status: string | null;
  total_amount: number;
  currency: string;
  ordered_at: string;
}

export default function OrdersPage() {
  const orders = useQuery({
    queryKey: ["orders-list"],
    queryFn: () => apiRequest<Order[]>("/orders"),
    staleTime: 15_000,
  });

  return (
    <>
      <PageHeader
        eyebrow="E-Commerce & Sales"
        title="Orders"
        description="Synchronized customer orders from connected stores (WooCommerce, Shopify) with financial and fulfillment tracking."
        onRefresh={() => orders.refetch()}
      />

      {orders.isLoading && <LoadingSkeleton />}
      {orders.isError && <ErrorState title="Failed to load orders" detail="Could not retrieve orders list." />}

      {orders.data && orders.data.length === 0 && (
        <EmptyState title="No orders found" detail="Orders synced from Shopify, WooCommerce, or API will appear here." />
      )}

      {orders.data && orders.data.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-[var(--border)] bg-[var(--surface)]">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--border)] bg-[var(--surface-2)] text-muted uppercase">
              <tr>
                <th className="p-3">Order Number</th>
                <th className="p-3">Order Status</th>
                <th className="p-3">Payment Status</th>
                <th className="p-3">Fulfillment</th>
                <th className="p-3">Total Amount</th>
                <th className="p-3">Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)] font-medium">
              {orders.data.map((o) => (
                <tr key={o.id} className="hover:bg-white/[0.02]">
                  <td className="p-3 font-mono font-bold text-foreground">
                    <div>{o.order_number}</div>
                    {o.external_order_id && <div className="text-[10px] text-muted">ID: {o.external_order_id}</div>}
                  </td>
                  <td className="p-3">
                    <StatusBadge value={o.status} />
                  </td>
                  <td className="p-3">
                    <StatusBadge value={o.financial_status || "unknown"} />
                  </td>
                  <td className="p-3">
                    <StatusBadge value={o.fulfillment_status || "unfulfilled"} />
                  </td>
                  <td className="p-3 font-mono font-bold">
                    {o.currency === "BDT" ? "৳" : o.currency || "$"}{o.total_amount}
                  </td>
                  <td className="p-3 text-muted">{formatDate(o.ordered_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
