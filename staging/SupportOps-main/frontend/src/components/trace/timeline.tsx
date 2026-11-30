"use client";

import { useMemo, useState } from "react";
import { Bot, CheckCircle2, CircleAlert, Clock3, MessageSquare, Route, ShieldCheck, Ticket, UserRound } from "lucide-react";
import { JsonViewer } from "@/components/ui/json-viewer";
import { StatusBadge } from "@/components/ui/status-badge";
import { cn, formatDate, formatDuration, humanize } from "@/lib/utils";
import type { TraceEvent } from "@/types/domain";

const eventIcons = {
  ticket: Ticket,
  message: MessageSquare,
  agent_run: Bot,
  agent_step: Bot,
  approval: ShieldCheck,
  assignment: UserRound,
  lifecycle: Route,
};

const humanizeTerm = (term: string | null | undefined): string => {
  if (!term) return "N/A";
  const mapping: Record<string, string> = {
    initialize_run: "AI analysis started",
    load_context: "Customer and ticket context loaded",
    classify_ticket: "Issue classified",
    retrieve_customer_context: "Customer history retrieved",
    retrieve_policy: "Relevant policy found",
    score_risk: "Risk assessed",
    select_queue: "Support queue recommended",
    waiting_for_approval: "Waiting for approval",
    supervisor_handoff: "Supervisor review",
    manual_review: "Manual review required",
    missing_verified_order: "Verified order missing",
    refund_review: "Refund review",
    tier_1: "Tier 1 Support",
    tier_2: "Tier 2 Support",
    escalation: "Escalated Queue",
  };
  return mapping[term] ?? term.replace(/^[a-z]/, (m) => m.toUpperCase()).replaceAll("_", " ");
};

export function Timeline({ events, onSelect }: { events: TraceEvent[]; onSelect?: (event: TraceEvent) => void }) {
  const [filter, setFilter] = useState("all");
  const categories = useMemo(() => ["all", ...Array.from(new Set(events.map((event) => event.source_type)))], [events]);
  const ordered = useMemo(
    () => [...events].sort((a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime()).filter((event) => filter === "all" || event.source_type === filter),
    [events, filter],
  );

  return (
    <div>
      <div className="mb-5 flex flex-wrap gap-2" aria-label="Timeline category filters">
        {categories.map((category) => (
          <button
            key={category}
            onClick={() => setFilter(category)}
            className={cn(
              "rounded-full border px-3.5 py-1.5 text-xs font-bold transition-all",
              filter === category
                ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                : "border-[var(--border)] bg-[var(--surface-2)] text-muted-foreground hover:bg-[var(--surface-3)]"
            )}
          >
            {humanize(category)}
          </button>
        ))}
      </div>
      <ol className="relative ml-4 border-l border-[var(--border)]">
        {ordered.map((event) => {
          const Icon = eventIcons[event.source_type as keyof typeof eventIcons] ?? Clock3;
          return (
            <li key={`${event.source_type}-${event.event_id}`} className="relative pb-7 pl-8">
              <span className="absolute -left-4 top-0 grid h-8 w-8 place-items-center rounded-full border border-[var(--border)] bg-[var(--surface)] text-[var(--accent)] shadow-sm">
                <Icon size={14} />
              </span>
              <article className="panel border border-[var(--border)] rounded-2xl overflow-hidden shadow-sm hover:shadow-md transition-shadow">
                <button className="w-full p-5 text-left bg-[var(--surface)] hover:bg-[var(--surface-2)] transition-colors" onClick={() => onSelect?.(event)}>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">
                        {humanize(event.source_type)} · Step #{event.sequence}
                      </p>
                      <h3 className="mt-1 font-extrabold text-base text-[var(--fg-primary)]">
                        {humanizeTerm(event.title)}
                      </h3>
                    </div>
                    <div className="flex items-center gap-2">
                      {event.status && <StatusBadge value={event.status} />}
                      <time className="text-xs text-muted-foreground">{formatDate(event.timestamp)}</time>
                    </div>
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{event.summary}</p>
                  <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
                    {event.duration_ms != null && (
                      <span className="flex items-center gap-1">
                        <strong>Duration:</strong> {formatDuration(event.duration_ms)}
                      </span>
                    )}
                    {event.confidence != null && (
                      <span className="flex items-center gap-1">
                        <strong>Confidence:</strong> {Math.round(event.confidence * 100)}%
                      </span>
                    )}
                    {(event.reason_codes ?? []).length > 0 && (
                      <div className="flex flex-wrap items-center gap-1">
                        <strong>Reasons:</strong>
                        {(event.reason_codes ?? []).map((code) => (
                          <span key={code} className="inline-block px-1.5 py-0.5 rounded bg-[var(--surface-3)] font-mono text-[var(--accent)] text-[10px]">
                            {humanizeTerm(code)}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                  {event.error_message && (
                    <p className="mt-3 flex items-center gap-2 rounded-xl bg-red-50/80 p-3 text-xs text-red-800 border border-red-100 dark:bg-red-950/20 dark:text-red-200 dark:border-red-900/30">
                      <CircleAlert size={14} /> {event.error_message}
                    </p>
                  )}
                </button>
                {!onSelect && (Object.keys(event.metadata_json ?? {}).length > 0 || Object.keys(event.output_json ?? {}).length > 0) && (
                  <details className="border-t border-[var(--border)] p-4 bg-[var(--surface-2)]">
                    <summary className="cursor-pointer text-xs font-bold text-muted-foreground hover:text-[var(--fg-primary)] select-none">
                      View technical data
                    </summary>
                    <div className="mt-3 text-xs">
                      <JsonViewer value={{ output: event.output_json, metadata: event.metadata_json }} />
                    </div>
                  </details>
                )}
              </article>
            </li>
          );
        })}
      </ol>
      {!ordered.length && (
        <div className="panel p-8 text-center text-sm text-muted-foreground border border-[var(--border)] rounded-2xl">
          <CheckCircle2 className="mx-auto mb-3 text-muted-foreground" size={24} />
          No events match this filter.
        </div>
      )}
    </div>
  );
}
