"use client";

import { useParams, useSearchParams } from "next/navigation";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState, useRef } from "react";
import {
  ArrowLeft,
  BrainCircuit,
  ChevronDown,
  ChevronUp,
  Clock,
  Menu,
  MessageSquare,
  MoreHorizontal,
  Package,
  RefreshCw,
  ShieldAlert,
  User,
  Cpu,
  Bot,
  UserCheck,
  X,
} from "lucide-react";
import { ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge, PriorityBadge } from "@/components/ui/status-badge";
import { InternalNoteList } from "@/components/workspace/internal-note-list";
import {
  SLAIndicator,
  AllowedActionsPanel,
} from "@/components/workspace/lifecycle-controls";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import {
  acknowledgeStaffMessageReceipt,
  updateStaffTyping,
  createResponseDraft,
  updateResponseDraft,
  sendResponseDraft,
} from "@/lib/api/client";
import { useTicketEvents } from "@/hooks/use-ticket-events";
import { formatDate, humanize } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import { useAgents } from "@/hooks/use-agents";
import { ChatShell, adaptStaffMessages, splitDraftResponse } from "@/components/chat";
import type { WorkspaceRead } from "@/types/domain";
import type { ConversationWorkspace } from "@/types/domain";

// ---------------------------------------------------------------------------
// Section shell
// ---------------------------------------------------------------------------

interface SectionProps {
  icon: React.ReactNode;
  title: string;
  children: React.ReactNode;
  id?: string;
  collapsible?: boolean;
  defaultOpen?: boolean;
}

function Section({
  icon,
  title,
  children,
  id,
  collapsible = false,
  defaultOpen = true,
}: SectionProps) {
  const [isOpen, setIsOpen] = useState(defaultOpen);
  return (
    <section id={id} className="border-b border-[var(--border)] py-4 last:border-b-0">
      <div 
        className={`mb-3 flex items-center justify-between ${collapsible ? "cursor-pointer" : ""}`}
        onClick={() => collapsible && setIsOpen(!isOpen)}
      >
        <div className="flex items-center gap-2">
          <span className="text-[var(--accent)]">{icon}</span>
          <h2 className="text-xs font-extrabold uppercase tracking-[0.12em] text-muted">{title}</h2>
        </div>
        {collapsible && (
          <span className="text-[var(--fg-muted)]">
            {isOpen ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          </span>
        )}
      </div>
      {isOpen && children}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Customer section
// ---------------------------------------------------------------------------

function CustomerSection({ customer }: { customer: WorkspaceRead["customer"] }) {
  if (!customer) return <p className="text-sm text-muted">Customer details will appear when available.</p>;
  return (
    <div className="space-y-3 text-sm">
      <div>
        <p className="font-semibold text-[var(--fg-primary)]">{customer.full_name || "Customer"}</p>
        {customer.email ? <p className="break-all text-muted">{customer.email}</p> : null}
        {customer.phone ? <p className="text-muted">{customer.phone}</p> : null}
      </div>
      {customer.risk_flag ? (
        <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/20 bg-rose-500/10 px-2 py-1 text-xs font-bold text-rose-600 dark:text-rose-400">
          <ShieldAlert size={11} /> Risk flag
        </span>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Order section
// ---------------------------------------------------------------------------

function OrderSection({ order }: { order: WorkspaceRead["order"] }) {
  if (!order) return <p className="text-sm text-muted">No order is linked to this conversation.</p>;
  return (
    <div className="space-y-3 text-sm">
      <div>
        <p className="font-mono text-base font-extrabold text-[var(--fg-primary)]">{order.order_number}</p>
        <p className="mt-1 font-bold text-[var(--fg-primary)]">
          {order.currency || "USD"} {order.total_amount ? Number(order.total_amount).toFixed(2) : "0.00"}
        </p>
      </div>
      <div className="flex flex-wrap gap-1.5">
        <span className="rounded-full border border-blue-500/20 bg-blue-500/10 px-2 py-0.5 text-[10px] font-bold text-blue-600 dark:text-blue-300">
          {humanize(order.status)}
        </span>
        <span className="rounded-full border border-amber-500/20 bg-amber-500/10 px-2 py-0.5 text-[10px] font-bold text-amber-700 dark:text-amber-300">
          {humanize(order.payment_status)}
        </span>
        <span className="rounded-full border border-purple-500/20 bg-purple-500/10 px-2 py-0.5 text-[10px] font-bold text-purple-700 dark:text-purple-300">
          {humanize(order.fulfillment_status)}
        </span>
      </div>
      {order.tracking_number ? (
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-muted">Tracking</p>
          <p className="font-mono text-xs text-[var(--fg-primary)]">{order.tracking_number}</p>
        </div>
      ) : null}
      {order.items?.[0] ? (
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-muted">Item</p>
          <p className="font-semibold text-[var(--fg-primary)]">{order.items[0].product_name}</p>
          <p className="text-xs text-muted">SKU {order.items[0].sku} · Qty {order.items[0].quantity}</p>
        </div>
      ) : null}
    </div>
  );
}

function NextActionPanel({
  ticket,
  actions,
  approvalDetail,
}: {
  ticket: WorkspaceRead["ticket"];
  actions: WorkspaceRead["allowed_actions"];
  approvalDetail?: string | null;
}) {
  const action = (() => {
    if (ticket.status === "waiting_for_approval") {
      return {
        eyebrow: "Supervisor review",
        title: "Review the pending approval",
        detail: approvalDetail
          ? "Open the approval packet before replying to the customer."
          : "An approval is required, but no approval detail link is available yet.",
        href: approvalDetail ?? null,
        label: approvalDetail ? "Open approval" : "Approval detail unavailable",
      };
    }
    if (ticket.status === "waiting_for_customer") {
      return {
        eyebrow: "Waiting for customer",
        title: "Waiting for the customer’s reply",
        detail: "The customer has the next move. No action is required right now.",
        href: "#ws-conversation",
        label: "Send optional follow-up",
      };
    }
    if (actions?.can_send_response) {
      return {
        eyebrow: "Recommended next step",
        title: "Reply to the customer",
        detail: "Use the composer to send a concise, customer-safe response with any needed attachments.",
        href: "#ws-conversation",
        label: "Jump to composer",
      };
    }
    if (actions?.can_start_work) {
      return {
        eyebrow: "Ticket is ready",
        title: "Start work before replying",
        detail: "Start work when the ticket is ready for your team.",
        href: "#ws-actions",
        label: "Review action",
      };
    }
    if (ticket.status === "resolved" || ticket.status === "closed") {
      return {
        eyebrow: "Conversation complete",
        title: humanize(ticket.status),
        detail: "Review the conversation history and reopen only if the customer follows up.",
        href: "#ws-conversation",
        label: "Review conversation",
      };
    }
    return {
      eyebrow: "Next step",
      title: actions?.send_block_reason ? "Response unavailable" : "Review ticket context",
      detail: actions?.send_block_reason
        ? "This conversation needs another action before a reply can be sent."
        : "Check the customer, order, and AI assistance before acting.",
      href: "#ws-actions",
      label: "Review action",
    };
  })();

  return (
    <section className="panel rounded-2xl border border-amber-500/20 bg-amber-500/5 p-5 shadow-sm">
      <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-600 dark:text-amber-400">
        <Clock size={14} /> {action.eyebrow}
      </div>
      <div className="text-sm font-bold text-[var(--fg-primary)]">{action.title}</div>
      <p className="mt-2 text-xs leading-5 text-muted">{action.detail}</p>
      {action.href ? (
        <Link href={action.href} className="button-primary mt-4 flex w-full justify-center py-2 text-xs">
          {action.label}
        </Link>
      ) : (
        <button type="button" className="button-secondary mt-4 w-full justify-center py-2 text-xs" disabled>
          {action.label}
        </button>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// AI context section (Right Panel)
// ---------------------------------------------------------------------------

type RankedSuggestion = {
  id: string;
  rank: number;
  label: string;
  customer_reply: string;
  recommended_action: string;
  evidence: string;
  confidence: string | number;
  requires_approval: boolean;
  recommended: boolean;
  provider?: string;
  fallback_reason?: string | null;
  attachment_notice?: string | null;
};

function AIContextSection({
  ai,
  onInsertSuggestion,
  ticketStatus,
}: {
  ai: WorkspaceRead["ai_context"] | undefined;
  onInsertSuggestion: (text: string) => void;
  ticketStatus: string;
}) {
  const [expandedSuggestionId, setExpandedSuggestionId] = useState<string | null>(null);

  if (!ai) return <p className="text-sm text-muted">SupGent Assist will appear when a safe suggestion is available.</p>;

  const { internalRecommendation, customerSafeReply } = splitDraftResponse(ai.draft_response);
  const rankedSuggestions = ((ai as unknown as { suggestions?: RankedSuggestion[] }).suggestions ?? [])
    .slice()
    .sort((a, b) => a.rank - b.rank);
  const meaningfulFields: Array<[string, React.ReactNode]> = [];

  if (ai.intent) {
    meaningfulFields.push(["Intent", humanize(ai.intent)]);
  }
  if (ai.risk) {
    meaningfulFields.push([
      "Risk",
      <span
        key="risk"
        className={`inline-block rounded px-2 py-0.5 text-xs font-bold ${
          ai.risk === "high" || ai.risk === "critical"
            ? "bg-rose-500/10 text-rose-600 dark:text-rose-300"
            : "bg-blue-500/10 text-blue-600 dark:text-blue-300"
        }`}
      >
        {humanize(ai.risk)}
      </span>,
    ]);
  }
  if (ai.queue_recommendation) {
    meaningfulFields.push(["Specialty", humanize(ai.queue_recommendation)]);
  }

  return (
    <div className="space-y-3 text-sm">
      <div>
        <h3 className="text-sm font-extrabold text-[var(--fg-primary)]">Operator guidance</h3>
        <p className="mt-1 text-xs leading-5 text-muted">Suggestions are drafts for human review.</p>
      </div>

      {meaningfulFields.length > 0 ? (
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-2 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-3">
          {meaningfulFields.map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-xs font-bold uppercase tracking-wider text-muted">{label}</dt>
              <dd className="text-xs font-semibold text-[var(--fg-primary)]">{value}</dd>
            </div>
          ))}
        </dl>
      ) : null}

      {rankedSuggestions.length > 0 ? (
        <div className="space-y-3 pt-2">
          {rankedSuggestions.map((suggestion) => {
            const expanded = expandedSuggestionId === suggestion.id;
            return (
              <article
                key={suggestion.id}
                className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
                      {ticketStatus === "waiting_for_customer" ? "Optional follow-up" : "Suggested reply"}
                    </p>
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-bold text-[var(--fg-primary)]">
                        {suggestion.label}
                      </p>
                      {suggestion.recommended && (
                        <span className="rounded-full bg-emerald-500/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
                          Recommended
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-muted">
                      {suggestion.requires_approval ? "Approval required before final outcome" : "Ready for human review"}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="button-secondary px-3 py-1.5 text-xs"
                    onClick={() => onInsertSuggestion(suggestion.customer_reply)}
                  >
                    Insert draft
                  </button>
                </div>
                {suggestion.attachment_notice && (
                  <p className="mt-3 rounded-lg border border-amber-500/20 bg-amber-500/10 p-2 text-xs font-medium text-amber-800 dark:text-amber-200">
                    {suggestion.attachment_notice}
                  </p>
                )}
                <p className="mt-3 whitespace-pre-wrap text-xs leading-relaxed text-[var(--fg-primary)]">
                  {suggestion.customer_reply}
                </p>
                <div className="mt-3 rounded-lg bg-[var(--bg-primary)] p-2 text-xs">
                  <span className="font-bold text-muted">Recommended action: </span>
                  <span className="text-[var(--fg-primary)]">{suggestion.recommended_action}</span>
                </div>
                <button
                  type="button"
                  className="mt-3 text-xs font-bold text-[var(--accent)] hover:underline"
                  onClick={() => setExpandedSuggestionId(expanded ? null : suggestion.id)}
                >
                  {expanded ? "Hide evidence" : "Show evidence"}
                </button>
                {expanded && (
                  <div className="mt-2 rounded-lg border border-[var(--border)] bg-[var(--bg-primary)] p-3 text-xs leading-5 text-muted">
                    <p>{suggestion.evidence}</p>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      ) : customerSafeReply ? (
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-4 mt-3">
          <p className="text-xs font-bold text-muted-foreground uppercase tracking-wider mb-2 text-emerald-600">
            {ticketStatus === "waiting_for_customer" ? "Optional follow-up" : "Suggested reply"}
          </p>
          <p className="text-xs leading-relaxed text-[var(--fg-primary)] whitespace-pre-wrap">{customerSafeReply}</p>
          <button
            type="button"
            className="button-secondary mt-3 px-3 py-1.5 text-xs"
            onClick={() => onInsertSuggestion(customerSafeReply)}
          >
            Insert draft
          </button>
        </div>
      ) : (
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-4">
          <p className="text-sm font-semibold text-[var(--fg-primary)]">No safe suggestion available yet.</p>
          <p className="mt-1 text-xs text-muted">
            The assistant needs more conversation, order, or workflow context before suggesting a customer reply.
          </p>
        </div>
      )}

      {internalRecommendation ? (
        <details className="rounded-xl border border-purple-500/20 bg-purple-500/5 p-3">
          <summary className="cursor-pointer text-xs font-bold uppercase tracking-wider text-purple-700 dark:text-purple-300">
            AI summary
          </summary>
          <p className="mt-2 whitespace-pre-wrap text-xs leading-relaxed text-[var(--fg-primary)]">{internalRecommendation}</p>
        </details>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Notifications section
// ---------------------------------------------------------------------------

function NotificationsSection({
  notifications,
}: {
  notifications: { unread_count: number; latest_notifications?: unknown[] | null };
}) {
  const items = (notifications.latest_notifications ?? []) as Array<{
    id: string;
    type: string;
    created_at: string;
    is_read: boolean;
  }>;

  if (notifications.unread_count === 0 && items.length === 0) return null;

  return (
    <div>
      {notifications.unread_count > 0 && (
        <p className="mb-2 text-xs font-semibold text-[var(--accent)]">
          {notifications.unread_count} unread notifications
        </p>
      )}
      {items.length > 0 ? (
        <ul className="space-y-1.5">
          {items.map((n) => (
            <li
              key={n.id}
              className={`flex items-center justify-between rounded-lg px-3 py-2 text-sm ${
                n.is_read ? "bg-[var(--surface-2)]" : "border border-[var(--accent)] bg-[var(--surface)]"
              }`}
            >
              <span>{humanize(n.type)}</span>
              <span className="text-xs text-muted">
                {new Date(n.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function runtimeLabel(value: string) {
  const labels: Record<string, string> = {
    active: "Active",
    ai_working: "AI handling",
    human_working: "Human handling",
    waiting_customer: "Waiting for customer",
    waiting_approval: "Waiting for approval",
    handoff_pending: "Handoff pending",
    resolved: "Resolved",
  };
  return labels[value] ?? humanize(value);
}

function OwnershipCard({ ownership }: { ownership?: ConversationWorkspace["ownership"] }) {
  if (!ownership) {
    return (
      <Section icon={<UserCheck size={16} />} title="Ownership">
        <p className="text-sm text-muted">Ownership context is available when opened from the dashboard inbox.</p>
      </Section>
    );
  }
  const owner =
    ownership.type === "ai"
      ? "SupGent AI"
      : ownership.type === "human"
        ? ownership.agent_name ?? "Human teammate"
        : "Unassigned";
  return (
    <Section icon={<UserCheck size={16} />} title="Ownership">
      <div className="space-y-3 text-sm">
        <div className="rounded-xl border border-violet-200 bg-violet-50 p-3">
          <p className="text-xs font-bold uppercase tracking-wider text-violet-700">Current owner</p>
          <p className="mt-1 text-base font-extrabold text-violet-950">{owner}</p>
        </div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5">
          <dt className="font-medium text-muted">Runtime</dt>
          <dd>{runtimeLabel(ownership.runtime_state)}</dd>
          {ownership.changed_at ? (
            <>
              <dt className="font-medium text-muted">Changed</dt>
              <dd>{formatDate(ownership.changed_at)}</dd>
            </>
          ) : null}
        </dl>
      </div>
    </Section>
  );
}

function AIStatusCard({ ai }: { ai?: ConversationWorkspace["ai"] }) {
  if (!ai) {
    return (
      <Section icon={<Bot size={16} />} title="AI">
        <p className="text-sm text-muted">SupGent AI status will appear when available.</p>
      </Section>
    );
  }
  return (
    <Section icon={<Bot size={16} />} title="AI">
      <div className="space-y-3 text-sm">
        <div className="flex flex-wrap gap-2">
          <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${ai.available ? "bg-violet-50 text-violet-700 dark:bg-violet-500/10 dark:text-violet-200" : "bg-surface-secondary text-text-secondary"}`}>
            {ai.available ? "Available" : "Unavailable"}
          </span>
          <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${ai.working ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-200" : "bg-surface-secondary text-text-secondary"}`}>
            {ai.working ? "Working now" : "Idle"}
          </span>
        </div>
        {ai.current_goal ? (
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-muted">Recommendation</p>
            <p className="mt-1 leading-6 text-[var(--fg-primary)]">{ai.current_goal}</p>
          </div>
        ) : null}
      </div>
    </Section>
  );
}

function ConversationApprovalCards({ approvals }: { approvals?: ConversationWorkspace["approvals"] }) {
  if (!approvals || approvals.length === 0) return null;
  return (
    <Section icon={<ShieldAlert size={16} />} title="Approval Cards" id="ws-aggregate-approvals">
      <div className="space-y-3">
        {approvals.map((approval) => (
          <article key={approval.id} className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm">
            <p className="text-xs font-bold uppercase tracking-wider text-amber-700">{humanize(approval.type ?? "approval")}</p>
            <p className="mt-1 font-semibold text-amber-950">{approval.requested_action ?? "Approval requested"}</p>
            {approval.ai_summary ? <p className="mt-2 text-xs leading-5 text-amber-900">{approval.ai_summary}</p> : null}
            {approval.risk_context ? <p className="mt-2 text-xs font-medium text-amber-800">{approval.risk_context}</p> : null}
            <Link href={`/dashboard/approvals/${approval.id}`} className="mt-3 inline-block text-xs font-bold text-[var(--accent)] hover:underline">
              Open approval
            </Link>
          </article>
        ))}
      </div>
    </Section>
  );
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default function AgentWorkspacePage() {
  const { ticketId } = useParams<{ ticketId: string }>();
  const searchParams = useSearchParams();
  const conversationId = searchParams.get("conversation_id");
  const { user, role } = useAuth();
  const queryClient = useQueryClient();
  const [customerOnline, setCustomerOnline] = useState(false);
  const [customerIsTyping, setCustomerIsTyping] = useState(false);
  const [insertedSuggestion, setInsertedSuggestion] = useState("");
  const [contextOpen, setContextOpen] = useState(false);
  const acknowledgedReceipts = useRef(new Set<string>());

  const invalidateWorkspaceQueries = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["dashboard", "conversation-workspace", conversationId] }),
      queryClient.invalidateQueries({ queryKey: ["workspace", ticketId] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard", "inbox"] }),
      queryClient.invalidateQueries({ queryKey: ["ticket"] }),
    ]);
  };

  const aggregateWorkspace = useQuery({
    queryKey: ["dashboard", "conversation-workspace", conversationId],
    queryFn: () => apiRequest<ConversationWorkspace>(`/dashboard/conversations/${conversationId}/workspace`),
    enabled: Boolean(conversationId),
    staleTime: 30_000,
    refetchInterval: 60_000,
  });

  const legacyWorkspace = useQuery({
    queryKey: ["workspace", ticketId],
    queryFn: () => apiRequest<WorkspaceRead>(`/tickets/${ticketId}/workspace`),
    enabled: !conversationId,
    staleTime: 30_000,
    refetchInterval: 60_000,
  });

  const workspaceData = aggregateWorkspace.data?.workspace ?? legacyWorkspace.data;
  const workspaceIsLoading = conversationId ? aggregateWorkspace.isLoading : legacyWorkspace.isLoading;
  const workspaceIsError = conversationId ? aggregateWorkspace.isError : legacyWorkspace.isError;
  const workspaceError = conversationId ? aggregateWorkspace.error : legacyWorkspace.error;
  const refetchWorkspace = () => conversationId ? aggregateWorkspace.refetch() : legacyWorkspace.refetch();

  const canInteractWithCustomer = Boolean(
    workspaceData?.allowed_actions?.can_interact_with_customer,
  );

  useTicketEvents({
    ticketId,
    scope: "staff",
    enabled: canInteractWithCustomer,
    onOpen: invalidateWorkspaceQueries,
    onMessageCommitted: invalidateWorkspaceQueries,
    onPresenceChanged: (event) => {
      if (event.actor_role === "customer") {
        setCustomerOnline(event.presence === "online");
      }
    },
    onTyping: (event) => {
      if (event.actor_role !== "customer") return;
      setCustomerIsTyping(event.is_typing);
    },
    onReceipt: invalidateWorkspaceQueries,
  });

  const effectiveRole = role ?? user?.role;
  const isSupervisorOrAdmin = effectiveRole === "supervisor" || effectiveRole === "administrator";
  const { data: agents } = useAgents({ enabled: isSupervisorOrAdmin });

  const agentNameMap = useMemo(() => {
    const map: Record<string, { name: string; role: string }> = {};
    if (!agents) return map;
    for (const a of agents) {
      const name = a.user_full_name || "Support Specialist";
      const role = a.user_role === "admin" ? "Administrator" : a.user_role === "supervisor" ? "Supervisor" : "Support Specialist";
      map[a.id] = { name, role };
      map[a.user_id] = { name, role };
    }
    return map;
  }, [agents]);

  const assignmentPreview = useQuery({
    queryKey: ["assignment-preview", ticketId],
    queryFn: async () => {
      try {
        return await apiRequest<{ eligible_agents: Array<{ full_name: string; agent_profile_id?: string }>; inline_error?: string }>(
          `/assignments/tickets/${ticketId}/preview`,
          {
            method: "POST",
            body: { queue_id: null },
          }
        );
      } catch (err: unknown) {
        const error = err as { status?: number; message?: string };
        if (error.status === 409 || error.status === 422 || error.status === 403) {
          return { eligible_agents: [], inline_error: error.message || "Assignment preview unavailable." };
        }
        throw err;
      }
    },
    enabled: isSupervisorOrAdmin && Boolean(ticketId) && Boolean(workspaceData?.allowed_actions?.can_assign),
    staleTime: 30_000,
  });

  const customerMessageIds = useMemo(() => {
    const messages = workspaceData?.conversation?.messages ?? [];
    return messages
      .filter((message) => message.sender_type === "customer")
      .map((message) => String(message.id));
  }, [workspaceData?.conversation?.messages]);

  const acknowledgeOnce = useCallback((
    messageId: string,
    receipt: "delivered" | "read",
  ) => {
    if (!ticketId) return;
    const key = `${ticketId}:${messageId}:${receipt}`;
    if (acknowledgedReceipts.current.has(key)) return;
    acknowledgedReceipts.current.add(key);
    void acknowledgeStaffMessageReceipt(ticketId, messageId, receipt).catch(
      () => {
        acknowledgedReceipts.current.delete(key);
      },
    );
  }, [ticketId]);

  useEffect(() => {
    acknowledgedReceipts.current.clear();
  }, [ticketId, user?.id]);

  useEffect(() => {
    if (!ticketId || customerMessageIds.length === 0) return;
    if (!canInteractWithCustomer) return;
    const visible = document.visibilityState === "visible";
    const receipt = visible ? "read" : "delivered";
    customerMessageIds.forEach((messageId) => {
      acknowledgeOnce(messageId, receipt);
    });
  }, [acknowledgeOnce, canInteractWithCustomer, customerMessageIds, ticketId]);

  useEffect(() => {
    if (!ticketId || customerMessageIds.length === 0) return;
    if (!canInteractWithCustomer) return;
    const acknowledgeVisibleMessages = () => {
      if (document.visibilityState !== "visible") return;
      customerMessageIds.forEach((messageId) => {
        acknowledgeOnce(messageId, "read");
      });
    };
    document.addEventListener("visibilitychange", acknowledgeVisibleMessages);
    window.addEventListener("focus", acknowledgeVisibleMessages);
    return () => {
      document.removeEventListener("visibilitychange", acknowledgeVisibleMessages);
      window.removeEventListener("focus", acknowledgeVisibleMessages);
    };
  }, [acknowledgeOnce, canInteractWithCustomer, customerMessageIds, ticketId]);

  const typingTimeoutRef = useRef<number | null>(null);

  const handleTypingChange = (val: string) => {
    if (!ticketId) return;
    if (!canInteractWithCustomer) return;
    const isTyping = val.trim().length > 0;
    
    if (typingTimeoutRef.current) {
      window.clearTimeout(typingTimeoutRef.current);
    }
    
    typingTimeoutRef.current = window.setTimeout(() => {
      void updateStaffTyping(ticketId, isTyping).catch(() => undefined);
    }, 1000);
  };

  useEffect(() => {
    if (!customerIsTyping) return;
    const timeout = window.setTimeout(() => {
      setCustomerIsTyping(false);
    }, 8_000);
    return () => window.clearTimeout(timeout);
  }, [customerIsTyping]);

  if (workspaceIsLoading) return <LoadingSkeleton rows={6} />;
  if (workspaceIsError)
    return (
      <ErrorState
        title="Workspace unavailable"
        detail={workspaceError?.message}
        retry={() => refetchWorkspace()}
      />
    );

  const ws = workspaceData!;
  const ticket = ws.ticket;
  const actions = ws.allowed_actions;
  const currentUserId = user?.id ?? "";

  const createOrReuseDraft = async (
    text: string,
  ): Promise<{ id: string; version: number }> => {
    const activeDraft = workspaceData?.response_workflow?.active_draft;
    if (activeDraft) {
      const updated = await updateResponseDraft(ticketId, activeDraft.id, {
        current_text: text,
        expected_version: activeDraft.version,
      });
      return { id: updated.id, version: updated.version };
    }

    try {
      const created = await createResponseDraft(ticketId, {
        current_text: text,
        source_agent_run_id: null,
      });
      return { id: created.id, version: created.version };
    } catch (error) {
      if (
        isApiError(error)
        && (error.status === 409 || error.status === 422)
        && error.message.toLowerCase().includes("active draft")
      ) {
        const refreshed = await refetchWorkspace();
        const refreshedWorkspace = conversationId
          ? (refreshed.data as ConversationWorkspace | undefined)?.workspace
          : (refreshed.data as WorkspaceRead | undefined);
        const refreshedDraft = refreshedWorkspace?.response_workflow?.active_draft;
        if (refreshedDraft) {
          const updated = await updateResponseDraft(ticketId, refreshedDraft.id, {
            current_text: text,
            expected_version: refreshedDraft.version,
          });
          return { id: updated.id, version: updated.version };
        }
      }
      throw error;
    }
  };

  const handleComposerSubmit = async (text: string, attachments: unknown[]) => {
    if (!canInteractWithCustomer) return;
    const draft = await createOrReuseDraft(text);

    // Send the draft
    await sendResponseDraft(ticketId, draft.id, {
      expected_version: draft.version,
      attachments: attachments.length > 0
        ? (attachments as Array<{
            storage_key: string;
            file_name: string;
            content_type: string;
            file_size_bytes: number;
          }>).map((attachment) => ({
            storage_key: attachment.storage_key,
            file_name: attachment.file_name,
            content_type: attachment.content_type,
            file_size_bytes: attachment.file_size_bytes,
          }))
        : undefined,
    });
    handleTypingChange("");
    setInsertedSuggestion("");
    await invalidateWorkspaceQueries();
  };

  const handleSaveDraft = async (text: string) => {
    if (!canInteractWithCustomer) return;
    await createOrReuseDraft(text);
    setInsertedSuggestion("");
    await invalidateWorkspaceQueries();
  };

  const rawMessages = ws.conversation?.messages ?? [];
  const adaptedEvents = adaptStaffMessages(rawMessages, agentNameMap);

  // Split AI draft reply to separate internal reasoning and clean suggestion
  const { customerSafeReply } = splitDraftResponse(ws.ai_context?.draft_response);
  const activeDraftText = ws.response_workflow?.active_draft?.current_text || "";
  const { customerSafeReply: cleanDraftText } = splitDraftResponse(activeDraftText);

  const cleanSubject = ticket.subject.length > 72 ? `${ticket.subject.slice(0, 72)}...` : ticket.subject;
  const hasNotifications = Boolean(
    (ws.notifications?.unread_count ?? 0) > 0
      || (ws.notifications?.latest_notifications?.length ?? 0) > 0,
  );
  const assignmentVisible = Boolean(
    ws.assignment
      || assignmentPreview.data?.inline_error
      || (assignmentPreview.data?.eligible_agents && assignmentPreview.data.eligible_agents.length > 0),
  );
  const contextContent = (
    <div className="space-y-0">
      <Section icon={<User size={16} />} title="Customer" id="ws-customer">
        <CustomerSection customer={ws.customer} />
      </Section>

      <Section icon={<Package size={16} />} title="Order" id="ws-order">
        <OrderSection order={ws.order} />
      </Section>

      <OwnershipCard ownership={aggregateWorkspace.data?.ownership} />
      <AIStatusCard ai={aggregateWorkspace.data?.ai} />

      {ws.sla?.sla_minutes ? (
        <Section icon={<Clock size={16} />} title="SLA">
          <SLAIndicator sla={ws.sla} />
        </Section>
      ) : null}

      <ConversationApprovalCards approvals={aggregateWorkspace.data?.approvals} />

      <NextActionPanel
        ticket={ticket}
        actions={actions}
        approvalDetail={ws.links.approval_detail}
      />

      <Section icon={<BrainCircuit size={16} />} title="SupGent Assist" id="ws-ai-context">
        {ticket.internal_ai_summary ? (
          <details className="mb-3 rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3">
            <summary className="cursor-pointer text-xs font-bold uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
              AI summary
            </summary>
            <p className="mt-2 whitespace-pre-line text-xs leading-5 text-[var(--fg-primary)]">
              {ticket.internal_ai_summary}
            </p>
            {ticket.summary_current === false ? (
              <p className="mt-2 text-xs font-semibold text-amber-700 dark:text-amber-300">
                Refresh after recent updates.
              </p>
            ) : null}
          </details>
        ) : null}
        <AIContextSection
          ai={ws.ai_context}
          onInsertSuggestion={setInsertedSuggestion}
          ticketStatus={ticket.status}
        />
      </Section>

      <Section
        icon={<Cpu size={16} />}
        title="Internal notes"
        id="ws-internal-notes"
        collapsible
        defaultOpen={false}
      >
        <InternalNoteList
          notes={ws.internal_notes ?? []}
          ticketId={ticketId}
          canAdd={actions?.can_add_internal_note ?? false}
          canEditOwn={actions?.can_edit_own_note ?? false}
          currentUserId={currentUserId}
        />
      </Section>

      {assignmentVisible ? (
        <Section icon={<UserCheck size={16} />} title="Assignment" id="ws-assignment">
          {ws.assignment ? (
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-sm">
              {([
                ["Agent", ws.assignment.agent_full_name],
                ["Queue", ws.assignment.queue_name],
                ws.assignment.assignment_reason
                  ? ["Reason", ws.assignment.assignment_reason]
                  : null,
              ] as Array<[string, string] | null>)
                .filter((row): row is [string, string] => row !== null)
                .map(([label, value]) => (
                  <div key={label} className="contents">
                    <dt className="font-medium text-muted">{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
            </dl>
          ) : null}
          {assignmentPreview.data?.inline_error ? (
            <div className="mt-3 rounded bg-amber-50 p-2 text-xs text-amber-700 dark:bg-amber-500/10 dark:text-amber-200">
              {assignmentPreview.data.inline_error}
            </div>
          ) : null}
          {assignmentPreview.data?.eligible_agents && assignmentPreview.data.eligible_agents.length > 0 ? (
            <div className="mt-3 border-t border-[var(--border)] pt-3">
              <p className="mb-2 text-xs font-bold uppercase tracking-wider text-muted">Eligible agents</p>
              <ul className="space-y-1">
                {assignmentPreview.data.eligible_agents.map((agent) => (
                  <li key={agent.agent_profile_id ?? agent.full_name} className="text-xs font-semibold text-[var(--fg-primary)]">
                    {agent.full_name}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </Section>
      ) : null}

      {ws.approval ? (() => {
        const ap = ws.approval as Record<string, unknown>;
        const apRows: Array<[string, string]> = [
          ["Status", humanize(String(ap["status"] ?? ""))],
          ["Created", formatDate(String(ap["created_at"] ?? ""))],
          ...(ap["reviewer_notes"] ? [["Notes", String(ap["reviewer_notes"])] as [string, string]] : []),
        ];
        return (
          <Section icon={<ShieldAlert size={16} />} title="Supervisor review" id="ws-approval">
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-sm">
              {apRows.map(([label, value]) => (
                <div key={label} className="contents">
                  <dt className="font-medium text-muted">{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
            {ws.links.approval_detail ? (
              <Link
                href={ws.links.approval_detail}
                className="mt-3 block text-xs font-bold text-[var(--accent)] hover:underline"
              >
                View full approval →
              </Link>
            ) : null}
          </Section>
        );
      })() : null}

      {hasNotifications ? (
        <Section icon={<MoreHorizontal size={16} />} title="Updates" id="ws-notifications">
          <NotificationsSection notifications={ws.notifications ?? { unread_count: 0, latest_notifications: [] }} />
        </Section>
      ) : null}

      <Section icon={<MoreHorizontal size={16} />} title="More" id="ws-actions" collapsible defaultOpen={false}>
        {actions ? (
          <details className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-3">
            <summary className="cursor-pointer text-xs font-bold text-[var(--fg-primary)]">Available actions</summary>
            <div className="mt-3">
              <AllowedActionsPanel actions={actions} />
            </div>
          </details>
        ) : null}
        {isSupervisorOrAdmin && ws.ai_context ? (
          <details className="mt-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-3">
            <summary className="cursor-pointer text-xs font-bold text-[var(--fg-primary)]">Diagnostics</summary>
            <div className="mt-3 space-y-2 text-xs text-muted">
              {ws.ai_context.handoff_type ? <p>Handoff: {humanize(ws.ai_context.handoff_type)}</p> : null}
              {ws.ai_context.sla_recommendation ? <p>SLA target: {ws.ai_context.sla_recommendation} minutes</p> : null}
              {ws.ai_context.agent_run_status ? <p>Execution: {humanize(ws.ai_context.agent_run_status)}</p> : null}
              {ws.ai_context.reason_codes && Array.isArray(ws.ai_context.reason_codes) && ws.ai_context.reason_codes.length > 0 ? (
                <p>Reasons: {(ws.ai_context.reason_codes as string[]).map(humanize).join(", ")}</p>
              ) : null}
            </div>
          </details>
        ) : null}
      </Section>
    </div>
  );

  return (
    <div className="flex h-[calc(100vh-7rem)] min-h-[620px] flex-col overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface)] shadow-[var(--shadow-xs)]">
      <header className="flex shrink-0 flex-col gap-3 border-b border-[var(--border)] bg-[var(--surface)] px-3 py-3 sm:px-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-0">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <Link href="/dashboard/tickets" className="button-secondary inline-flex items-center gap-2 px-3 py-1.5 text-xs">
              <ArrowLeft size={14} /> Inbox
            </Link>
            <StatusBadge value={ticket.status} />
            <PriorityBadge value={ticket.priority} />
            {ws.assignment?.queue_name ? <StatusBadge>{humanize(ws.assignment.queue_name)}</StatusBadge> : null}
            <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${customerOnline ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300" : "bg-[var(--surface-2)] text-muted"}`}>
              {customerOnline ? "Customer online" : "Customer offline"}
            </span>
          </div>
          <h1 className="truncate text-lg font-extrabold tracking-tight text-[var(--fg-primary)] sm:text-xl">{cleanSubject}</h1>
          <p className="mt-1 text-sm text-muted">
            {ws.customer?.full_name || "Customer"}
            {ws.order?.order_number ? ` · ${ws.order.order_number}` : ""}
            {ticket.ticket_number ? ` · ${ticket.ticket_number}` : ""}
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <div className="xl:hidden">
            <button type="button" className="button-secondary inline-flex items-center gap-2 px-3 py-1.5 text-xs" onClick={() => setContextOpen(true)}>
              <Menu size={14} /> Context
            </button>
          </div>
          <button type="button" className="button-secondary inline-flex items-center gap-2 px-3 py-1.5 text-xs" onClick={() => refetchWorkspace()}>
            <RefreshCw size={14} /> Refresh
          </button>
        </div>
      </header>

      <div className="grid min-h-0 flex-1 xl:grid-cols-[minmax(0,1fr)_340px] 2xl:grid-cols-[minmax(0,1fr)_360px]">
        <main id="ws-conversation" className="min-w-0 overflow-hidden bg-[var(--bg-primary)] p-2 sm:p-3">
          {ws.conversation ? (
            <ChatShell
              events={adaptedEvents}
              authScope="staff"
              ticketId={ticketId}
              online={customerOnline}
              presenceLabel={ws.customer?.full_name || "Customer"}
              statusLabel={canInteractWithCustomer ? undefined : "Read-only workspace"}
              subtitles={[
                `Order: ${ws.order?.order_number || "None"}`,
                `Category: ${humanize(ticket.category)}`,
                ...(canInteractWithCustomer ? [] : ["Conversation controls are available to the assigned agent or supervisor."]),
              ]}
              isTyping={customerIsTyping}
              typingLabel="Customer"
              composerPlaceholder={
                canInteractWithCustomer
                  ? "Type a response to the customer..."
                  : "You can read this workspace, but cannot reply on this ticket."
              }
              onSubmit={handleComposerSubmit}
              aiSuggestion={ticket.status === "waiting_for_customer" ? null : customerSafeReply}
              onSaveDraft={handleSaveDraft}
              draftText={activeDraftText ? cleanDraftText : insertedSuggestion}
              onTypingChange={handleTypingChange}
              disabled={!canInteractWithCustomer}
            />
          ) : (
            <Section icon={<MessageSquare size={16} />} title="Live Conversation">
              <p className="text-sm text-muted">No conversation linked to this ticket.</p>
            </Section>
          )}
        </main>

        <aside id="ws-context-rail" className="hidden min-h-0 border-l border-[var(--border)] bg-[var(--surface)] xl:block">
          <div className="h-full overflow-y-auto px-4">
            {contextContent}
          </div>
        </aside>
      </div>

      {contextOpen ? (
        <div className="fixed inset-0 z-50 xl:hidden" role="dialog" aria-modal="true" aria-label="Conversation context">
          <button
            type="button"
            className="absolute inset-0 bg-black/40"
            aria-label="Close context"
            onClick={() => setContextOpen(false)}
          />
          <div className="absolute inset-y-0 right-0 flex w-full max-w-[390px] flex-col border-l border-[var(--border)] bg-[var(--surface)] shadow-2xl">
            <div className="flex items-center justify-between border-b border-[var(--border)] px-4 py-3">
              <h2 className="font-extrabold text-[var(--fg-primary)]">Conversation context</h2>
              <button type="button" className="icon-button" aria-label="Close context" onClick={() => setContextOpen(false)}>
                <X size={16} />
              </button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-4">
              {contextContent}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
