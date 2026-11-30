"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowRight, CheckCircle2, Clock3 } from "lucide-react";

import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { humanize, timeAgo } from "@/lib/utils";
import type { InboxItem, InboxListResponse } from "@/types/domain";

const PRIORITY_QUERY = {
  page: 1,
  page_size: 6,
};

function formatNumber(value: number | null | undefined) {
  return (value ?? 0).toLocaleString();
}

function customerLabel(item: InboxItem) {
  return item.customer_name ?? item.customer_email ?? "Unknown customer";
}

function conversationHref(item: InboxItem) {
  return `/dashboard/tickets/${item.ticket_id}/workspace?conversation_id=${item.conversation_id}`;
}

function urgencyLabels(item: InboxItem) {
  const labels: string[] = [];
  if (item.waiting_approval) labels.push("Approval");
  if (item.handoff_state) labels.push(humanize(item.handoff_state));
  if (item.sla_status && !["healthy", "not_tracked"].includes(item.sla_status)) {
    labels.push(humanize(item.sla_status));
  }
  if (item.unread) labels.push("Unread");
  return labels;
}

function PriorityRow({ item }: { item: InboxItem }) {
  const labels = urgencyLabels(item);
  const timestamp = item.latest_message_timestamp ?? item.updated_at;

  return (
    <tr className="align-top">
      <td className="min-w-[15rem]">
        <Link href={conversationHref(item)} className="group inline-flex max-w-full items-center gap-2 font-black text-[#22241F] hover:text-[#6D28D9] dark:text-[var(--fg-primary)]">
          <span className="truncate">{customerLabel(item)}</span>
          <ArrowRight size={13} className="shrink-0 opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
        </Link>
        <p className="mt-1 font-mono text-[11px] font-bold uppercase tracking-[.12em] text-muted">{item.ticket_number}</p>
        {item.latest_message_preview ? (
          <p className="mt-2 line-clamp-1 max-w-[22rem] text-xs leading-5 text-muted">{item.latest_message_preview}</p>
        ) : null}
      </td>
      <td className="min-w-[9rem] text-sm">
        <span className="font-semibold text-[#22241F] dark:text-[var(--fg-primary)]">{item.queue_name ?? "No queue"}</span>
        <p className="mt-1 text-xs text-muted">{humanize(item.owner_type)} owned</p>
      </td>
      <td>
        <StatusBadge variant={item.priority === "urgent" || item.priority === "high" ? "warning" : "gray"}>
          {humanize(item.priority)}
        </StatusBadge>
      </td>
      <td className="min-w-[10rem]">
        {labels.length ? (
          <div className="flex flex-wrap gap-1.5">
            {labels.map((label) => (
              <span key={label} className="rounded-full border border-amber-200 bg-amber-50 px-2 py-1 text-[11px] font-bold text-amber-800">
                {label}
              </span>
            ))}
          </div>
        ) : (
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-1 text-[11px] font-bold text-emerald-800">
            <CheckCircle2 size={12} /> Normal
          </span>
        )}
      </td>
      <td className="min-w-[7rem] text-xs font-semibold text-muted">
        <span className="inline-flex items-center gap-1">
          <Clock3 size={12} /> {timeAgo(timestamp)}
        </span>
      </td>
    </tr>
  );
}

export function CommandCenterPriorityWork({ title = "Priority work" }: { title?: string }) {
  const query = useQuery({
    queryKey: ["dashboard", "command-center-priority-work", PRIORITY_QUERY],
    queryFn: () => apiRequest<InboxListResponse>("/dashboard/inbox", { query: PRIORITY_QUERY }),
    retry: false,
    staleTime: 15_000,
  });

  return (
    <section className="overflow-hidden rounded-[22px] border border-[#E4E2DA] bg-white shadow-[0_12px_34px_rgba(32,35,28,0.06)] dark:border-[var(--border)] dark:bg-[var(--surface)]" aria-labelledby="priority-work-heading">
      <div className="flex flex-col gap-2 border-b border-[#ECEAE3] px-4 py-4 sm:flex-row sm:items-center sm:justify-between dark:border-[var(--border)]">
        <div>
          <h2 id="priority-work-heading" className="text-base font-black tracking-[-0.03em] text-[#22241F] dark:text-[var(--fg-primary)]">{title}</h2>
          <p className="mt-1 text-xs text-muted">Live work list from GET /dashboard/inbox.</p>
        </div>
        <Link href="/dashboard/tickets" className="inline-flex items-center gap-1 text-xs font-black text-[#6D28D9] hover:underline">
          Open inbox <ArrowRight size={13} />
        </Link>
      </div>

      {query.isLoading ? (
        <div className="space-y-2 p-4" aria-label="Loading priority work">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="h-12 animate-pulse rounded-xl bg-[#F1F0EA] dark:bg-[var(--surface-2)]" />
          ))}
        </div>
      ) : query.isError ? (
        <div className="m-4 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          Priority work could not be loaded from the inbox snapshot.
        </div>
      ) : query.data?.items.length ? (
        <>
          <div className="overflow-x-auto">
            <table>
              <thead>
                <tr>
                  <th>Conversation</th>
                  <th>Queue</th>
                  <th>Priority</th>
                  <th>Signals</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {query.data.items.map((item) => (
                  <PriorityRow key={`${item.conversation_id}:${item.ticket_id}`} item={item} />
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-[#ECEAE3] px-4 py-3 text-xs font-semibold text-muted dark:border-[var(--border)]">
            Showing {formatNumber(query.data.items.length)} of {formatNumber(query.data.total)} inbox conversations.
          </div>
        </>
      ) : (
        <div className="m-4 rounded-2xl border border-dashed border-emerald-200 bg-emerald-50 p-5 text-sm text-emerald-800">
          <AlertTriangle className="mb-2" size={18} />
          <p className="font-black">No priority work is waiting.</p>
          <p className="mt-1">The inbox returned no active conversations for this snapshot.</p>
        </div>
      )}
    </section>
  );
}
