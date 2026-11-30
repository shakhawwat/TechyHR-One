"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { formatDate } from "@/lib/utils";

interface CourierShipment {
  id: string;
  order_id: string | null;
  provider: string;
  consignment_id: string;
  tracking_code: string;
  status: string;
  recipient_name: string;
  recipient_phone: string;
  recipient_address: string;
  delivery_fee: number;
  cod_amount: number;
  created_at: string;
}

export default function DeliveryManagementPage() {
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [search, setSearch] = useState<string>("");

  const shipments = useQuery({
    queryKey: ["courier-shipments", statusFilter],
    queryFn: () => {
      const url = statusFilter === "all" ? "/courier/shipments" : `/courier/shipments?status=${statusFilter}`;
      return apiRequest<CourierShipment[]>(url);
    },
    staleTime: 10_000,
  });

  const filtered = (shipments.data || []).filter((s) => {
    if (!search) return true;
    const q = search.toLowerCase();
    return (
      s.tracking_code.toLowerCase().includes(q) ||
      s.consignment_id.toLowerCase().includes(q) ||
      s.recipient_name.toLowerCase().includes(q) ||
      s.recipient_phone.toLowerCase().includes(q)
    );
  });

  return (
    <>
      <PageHeader
        eyebrow="Logistics & Delivery"
        title="Delivery Management"
        description="Official account-authorized Pathao Courier and Steadfast Courier shipment management, tracking status synchronization, and delivery timelines."
        onRefresh={() => shipments.refetch()}
      />

      {shipments.isLoading && <LoadingSkeleton />}
      {shipments.isError && <ErrorState title="Failed to load shipments" detail="Could not retrieve courier shipments." />}

      {shipments.data && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-2">
              {["all", "pending", "in_transit", "delivered", "failed", "returned"].map((st) => (
                <button
                  key={st}
                  onClick={() => setStatusFilter(st)}
                  className={`rounded-xl px-3 py-1.5 text-xs font-bold capitalize transition ${
                    statusFilter === st
                      ? "bg-[#16C2FF] text-black font-black"
                      : "bg-[var(--surface-2)] text-muted hover:text-foreground"
                  }`}
                >
                  {st.replace("_", " ")}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-2">
              <input
                type="text"
                placeholder="Search tracking code, recipient..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="field h-9 w-64 text-xs"
              />
            </div>
          </div>

          {filtered.length === 0 ? (
            <EmptyState title="No shipments found" detail="No courier consignments match your current filter or search criteria." />
          ) : (
            <div className="overflow-x-auto rounded-2xl border border-[var(--border)] bg-[var(--surface)]">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[var(--border)] bg-[var(--surface-2)] text-muted uppercase">
                  <tr>
                    <th className="p-3">Tracking / Consignment</th>
                    <th className="p-3">Courier Provider</th>
                    <th className="p-3">Status</th>
                    <th className="p-3">Recipient</th>
                    <th className="p-3">COD Amount</th>
                    <th className="p-3">Delivery Fee</th>
                    <th className="p-3">Created</th>
                    <th className="p-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)] font-medium">
                  {filtered.map((item) => (
                    <tr key={item.id} className="hover:bg-white/[0.02]">
                      <td className="p-3 font-mono font-bold">
                        <div>{item.tracking_code}</div>
                        <div className="text-[10px] text-muted">{item.consignment_id}</div>
                      </td>
                      <td className="p-3 font-bold uppercase tracking-wider">
                        <span className={`rounded-md px-2 py-0.5 text-[11px] ${
                          item.provider === "pathao" ? "bg-red-500/10 text-red-400" : "bg-emerald-500/10 text-emerald-400"
                        }`}>
                          {item.provider}
                        </span>
                      </td>
                      <td className="p-3">
                        <StatusBadge value={item.status} />
                      </td>
                      <td className="p-3">
                        <div className="font-bold">{item.recipient_name}</div>
                        <div className="text-[11px] text-muted">{item.recipient_phone}</div>
                        <div className="truncate max-w-[200px] text-[10px] text-muted">{item.recipient_address}</div>
                      </td>
                      <td className="p-3 font-mono font-bold">৳{item.cod_amount}</td>
                      <td className="p-3 font-mono text-muted">৳{item.delivery_fee}</td>
                      <td className="p-3 text-muted">{formatDate(item.created_at)}</td>
                      <td className="p-3">
                        <button
                          onClick={() => alert(`Syncing latest tracking for consignment ${item.consignment_id}...`)}
                          className="rounded-lg border border-white/10 px-2 py-1 text-[11px] font-bold hover:bg-white/[0.08]"
                        >
                          Sync Status
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </>
  );
}
