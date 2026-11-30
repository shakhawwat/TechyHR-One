"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { listCustomerTickets } from "@/lib/api/client";
import { formatDate, timeAgo } from "@/lib/utils";

export default function CustomerTicketsPage() {
  const query = useQuery({
    queryKey: ["customer", "tickets"],
    queryFn: () => listCustomerTickets(),
    refetchInterval: 15_000,
  });

  return (
    <main className="min-h-screen bg-[var(--background)] px-4 py-10 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-5xl">
        <div className="mb-6">
          <p className="eyebrow">Customer portal</p>
          <h1 className="mt-2 text-4xl font-extrabold tracking-tight">Your support tickets</h1>
          <p className="mt-3 max-w-2xl text-base leading-8 text-muted">
            Track your latest support conversations and open the ticket that needs your attention.
          </p>
        </div>

        {query.isLoading ? (
          <div className="panel p-8">Loading your tickets…</div>
        ) : query.isError ? (
          <div className="panel p-8">
            We couldn&apos;t load your tickets right now.
          </div>
        ) : (
          <div className="grid gap-4">
            {query.data?.items.map((ticket) => (
              <Link
                key={ticket.ticket_id}
                href={`/support/tickets/${ticket.ticket_id}`}
                className="interactive-strong rounded-[14px] border border-[var(--border)] bg-[var(--surface)] p-6"
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <p className="font-mono text-sm font-bold text-[var(--accent)]">{ticket.ticket_number}</p>
                    <h2 className="mt-2 text-xl font-bold">{ticket.subject}</h2>
                    {ticket.customer_facing_summary ? (
                      <p className="mt-2 rounded-2xl bg-emerald-50 px-4 py-3 text-sm leading-6 text-emerald-950">
                        {ticket.customer_facing_summary}
                      </p>
                    ) : null}
                    <p className="mt-2 text-sm text-muted">{ticket.last_message_preview ?? "No customer-visible updates yet."}</p>
                  </div>
                  <div className="rounded-full bg-[var(--surface-2)] px-4 py-2 text-sm font-semibold text-[var(--foreground)]">
                    {ticket.safe_status_label}
                  </div>
                </div>
                <div className="mt-5 flex flex-wrap gap-4 text-sm text-muted">
                  <span>Updated {timeAgo(ticket.updated_at)}</span>
                  <span>Opened {formatDate(ticket.created_at)}</span>
                  {ticket.last_message_at ? <span>Latest message {timeAgo(ticket.last_message_at)}</span> : null}
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </main>
  );
}
