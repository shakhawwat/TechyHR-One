"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  acknowledgeCustomerMessageReceipt,
  confirmCustomerResolution,
  declineCustomerFeedback,
  getCustomerTicket,
  getCustomerTicketMessages,
  postCustomerFollowUp,
  postCustomerFeedback,
  updateCustomerTyping,
} from "@/lib/api/client";
import { useTicketEvents } from "@/hooks/use-ticket-events";
import { isApiError } from "@/lib/api/errors";
import { formatDate, timeAgo } from "@/lib/utils";
import { ChatShell, adaptCustomerMessages } from "@/components/chat";
import { ChevronDown, ChevronUp, Star } from "lucide-react";

function nextIdempotencyKey() {
  if (
    typeof globalThis.crypto !== "undefined" &&
    typeof globalThis.crypto.randomUUID === "function"
  ) {
    return globalThis.crypto.randomUUID();
  }
  return `customer-followup-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function replyError(error: unknown) {
  if (!isApiError(error)) {
    return "We could not send your message right now.";
  }
  return error.message || "We could not send your message right now.";
}

export default function CustomerTicketDetailPage() {
  const { ticketId } = useParams<{ ticketId: string }>();
  const queryClient = useQueryClient();
  const [localError, setLocalError] = useState<string | null>(null);
  const [supportOnline, setSupportOnline] = useState(false);
  const [supportIsTyping, setSupportIsTyping] = useState(false);
  const [detailsOpen, setDetailsOpen] = useState(true);
  const [rating, setRating] = useState<number>(0);
  const [feedbackComment, setFeedbackComment] = useState("");
  const [feedbackSubmitted, setFeedbackSubmitted] = useState(false);
  const [feedbackDeclined, setFeedbackDeclined] = useState(false);
  const acknowledgedReceipts = useRef(new Set<string>());

  const invalidateTicketQueries = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["customer", "tickets"] }),
      queryClient.invalidateQueries({ queryKey: ["customer", "ticket", ticketId, "detail"] }),
      queryClient.invalidateQueries({ queryKey: ["customer", "ticket", ticketId, "messages"] }),
    ]);
  };

  const ticketEvents = useTicketEvents({
    ticketId,
    scope: "customer",
    onOpen: invalidateTicketQueries,
    onMessageCommitted: invalidateTicketQueries,
    onPresenceChanged: (event) => {
      if (event.actor_role === "support") {
        setSupportOnline(event.presence === "online");
      }
    },
    onTyping: (event) => {
      if (event.actor_role !== "support") return;
      setSupportIsTyping(event.is_typing);
    },
    onReceipt: invalidateTicketQueries,
  });

  const detailQuery = useQuery({
    queryKey: ["customer", "ticket", ticketId, "detail"],
    queryFn: () => getCustomerTicket(ticketId),
    enabled: Boolean(ticketId),
    refetchInterval: ticketEvents.isConnected ? 30_000 : 10_000,
  });

  const messagesQuery = useQuery({
    queryKey: ["customer", "ticket", ticketId, "messages"],
    queryFn: () => getCustomerTicketMessages(ticketId),
    enabled: Boolean(ticketId),
    refetchInterval: ticketEvents.isConnected ? 30_000 : 10_000,
  });

  const messages = useMemo(
    () => messagesQuery.data?.messages ?? [],
    [messagesQuery.data?.messages],
  );

  const supportMessageIds = useMemo(
    () =>
      messages
        .filter((message) => message.sender_type === "support_agent" || message.sender_type === "ai_agent")
        .map((message) => message.message_id),
    [messages],
  );

  const acknowledgeOnce = useCallback((
    messageId: string,
    receipt: "delivered" | "read",
  ) => {
    const key = `${ticketId}:${messageId}:${receipt}`;
    if (acknowledgedReceipts.current.has(key)) return;
    acknowledgedReceipts.current.add(key);
    void acknowledgeCustomerMessageReceipt(ticketId, messageId, receipt).catch(() => {
      acknowledgedReceipts.current.delete(key);
    });
  }, [ticketId]);

  useEffect(() => {
    if (!ticketId || supportMessageIds.length === 0) return;
    const visible = document.visibilityState === "visible";
    const receipt = visible ? "read" : "delivered";
    supportMessageIds.forEach((messageId) => {
      acknowledgeOnce(messageId, receipt);
    });
  }, [acknowledgeOnce, supportMessageIds, ticketId]);

  useEffect(() => {
    if (!ticketId || supportMessageIds.length === 0) return;
    const acknowledgeVisibleMessages = () => {
      if (document.visibilityState !== "visible") return;
      supportMessageIds.forEach((messageId) => {
        acknowledgeOnce(messageId, "read");
      });
    };
    document.addEventListener("visibilitychange", acknowledgeVisibleMessages);
    window.addEventListener("focus", acknowledgeVisibleMessages);
    return () => {
      document.removeEventListener("visibilitychange", acknowledgeVisibleMessages);
      window.removeEventListener("focus", acknowledgeVisibleMessages);
    };
  }, [acknowledgeOnce, supportMessageIds, ticketId]);

  useEffect(() => {
    if (!supportIsTyping) return;
    const timeout = window.setTimeout(() => {
      setSupportIsTyping(false);
    }, 8_000);
    return () => window.clearTimeout(timeout);
  }, [supportIsTyping]);

  const detail = detailQuery.data;
  const showResolutionConfirmation = Boolean(detail?.resolution_confirmation_required);
  const showFeedbackPrompt = Boolean(
    detail?.feedback_requested && !detail?.has_feedback && !feedbackSubmitted && !feedbackDeclined,
  );
  const hasAssignedAgent = Boolean(detail?.assigned_to_id);
  const supportStatusLabel = hasAssignedAgent
    ? (detail?.assigned_agent_name || "Support Specialist")
    : "Waiting for a support specialist";
  const supportSubtitles = hasAssignedAgent
    ? [
        supportOnline ? "Online" : "Currently offline",
        ...(ticketEvents.isReconnecting ? ["Live updates reconnecting…"] : []),
        "Channel: Web",
      ]
    : [
        "We’ll show assignment details here when a specialist is assigned.",
        ...(ticketEvents.isReconnecting ? ["Live updates reconnecting…"] : []),
      ];



  const mutation = useMutation({
    mutationFn: async ({ content, attachments }: { content: string; attachments: unknown[] }) =>
      postCustomerFollowUp(ticketId, {
        content,
        idempotency_key: nextIdempotencyKey(),
        attachments: attachments.length > 0
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          ? (attachments as any[]).map((a) => ({
              storage_key: a.storage_key,
              file_name: a.file_name,
              content_type: a.content_type,
              file_size_bytes: a.file_size_bytes,
            }))
          : undefined,
      }),
    onSuccess: async () => {
      await updateCustomerTyping(ticketId, false).catch(() => undefined);
      setLocalError(null);
      await invalidateTicketQueries();
    },
    onError: (error) => {
      setLocalError(replyError(error));
    },
  });

  const getFriendlyStatus = (statusCode: string) => {
    switch (statusCode) {
      case "in_progress":
        return "We’re working on it";
      case "waiting_for_customer":
        return "Waiting for your reply";
      case "waiting_for_approval":
        return "Action under review";
      case "resolution_proposed":
        return "Resolution proposed";
      case "resolved":
        return "Resolved";
      case "closed":
        return "Closed";
      default:
        return detail?.safe_status_label || "Active";
    }
  };

  const getStatusColorClass = (statusCode: string) => {
    switch (statusCode) {
      case "resolved":
      case "completed":
        return "bg-emerald-500/10 text-emerald-500 border-emerald-500/20";
      case "waiting_for_customer":
      case "waiting_for_approval":
      case "resolution_proposed":
        return "bg-amber-500/10 text-amber-500 border-amber-500/20";
      case "closed":
        return "bg-gray-500/10 text-gray-500 border-gray-500/20";
      default:
        return "bg-blue-500/10 text-blue-500 border-blue-500/20";
    }
  };

  const typingTimeoutRef = useRef<number | null>(null);

  const handleTypingChange = (val: string) => {
    if (!ticketId) return;
    const isTyping = val.trim().length > 0;
    
    if (typingTimeoutRef.current) {
      window.clearTimeout(typingTimeoutRef.current);
    }
    
    typingTimeoutRef.current = window.setTimeout(() => {
      void updateCustomerTyping(ticketId, isTyping).catch(() => undefined);
    }, 1000);
  };

  const handleComposerSubmit = async (text: string, attachments: unknown[]) => {
    await mutation.mutateAsync({ content: text, attachments });
  };

  const adaptedEvents = useMemo(() => adaptCustomerMessages(messages), [messages]);

  // Clean title for display without stray trailing fragments
  const cleanSubject = detail?.subject 
    ? (detail.subject.length > 50 ? detail.subject.slice(0, 50) + "..." : detail.subject)
    : "Loading conversation details...";

  return (
    <main className="min-h-screen bg-[var(--surface)] px-4 py-8 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-5xl">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-wider text-[var(--accent)] uppercase">Customer Portal</p>
            <h1 className="mt-1 text-3xl font-extrabold tracking-tight text-[var(--fg-primary)]">
              {detail?.ticket_number ?? "Support Ticket"}
            </h1>
            <p className="mt-1.5 text-base text-[var(--fg-muted)]">
              {cleanSubject}
            </p>
          </div>
          <Link className="px-4 py-2 border border-[var(--border)] rounded-full text-xs font-semibold hover:bg-[var(--bg-hover)] transition" href="/support/tickets">
            View all tickets
          </Link>
        </div>

        {detailQuery.isLoading ? (
          <div className="p-8 text-center text-[var(--fg-muted)]">Loading ticket details…</div>
        ) : detailQuery.isError || !detail ? (
          <div className="p-8 text-center text-red-500 border border-red-500/20 bg-red-500/5 rounded-2xl">
            We couldn&apos;t load this ticket right now. Please try refreshing.
          </div>
        ) : (
          <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
            {/* Unified Chat Shell */}
            <div className="flex flex-col h-[600px] gap-4">
              {detail.customer_facing_summary ? (
                <div className="rounded-3xl border border-emerald-100 bg-emerald-50/80 p-4 text-sm leading-6 text-emerald-950 shadow-sm">
                  <p className="mb-1 text-xs font-bold uppercase tracking-wider text-emerald-700">
                    Request summary
                  </p>
                  {detail.customer_facing_summary}
                </div>
              ) : null}
              {showResolutionConfirmation && (
                <div className="flex flex-col rounded-3xl bg-[var(--bg-secondary)] border border-[var(--border)] overflow-hidden shadow-sm p-4 items-center justify-center shrink-0">
                  <div className="flex flex-col items-center gap-3 text-center">
                    <p className="text-sm font-semibold text-[var(--fg-primary)]">Did this resolve your issue?</p>
                    <p className="max-w-md text-xs text-[var(--fg-muted)]">
                      If not, we’ll keep this ticket open and continue helping.
                    </p>
                    <div className="flex flex-wrap justify-center gap-2">
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            await confirmCustomerResolution(ticketId, true);
                            setLocalError(null);
                            await invalidateTicketQueries();
                          } catch (err) {
                            setLocalError(replyError(err));
                          }
                        }}
                        className="px-4 py-1.5 bg-[var(--brand)] text-white rounded-xl text-xs font-semibold hover:opacity-95 transition"
                      >
                        Yes, it’s resolved
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            await confirmCustomerResolution(ticketId, false);
                            setLocalError(null);
                            await invalidateTicketQueries();
                          } catch (err) {
                            setLocalError(replyError(err));
                          }
                        }}
                        className="px-4 py-1.5 border border-[var(--border)] rounded-xl text-xs font-semibold hover:bg-[var(--bg-hover)] transition"
                      >
                        No, I still need help
                      </button>
                    </div>
                    {localError && (
                      <p className="text-[10px] text-red-500 font-semibold">{localError}</p>
                    )}
                  </div>
                </div>
              )}

              {showFeedbackPrompt && (
                <div className="flex flex-col rounded-3xl bg-[var(--bg-secondary)] border border-[var(--border)] overflow-hidden shadow-sm p-4 items-center justify-center shrink-0">
                  <div className="flex flex-col items-center gap-2 w-full max-w-md">
                    <p className="text-xs font-medium text-[var(--fg-primary)]">How was your support experience?</p>
                    <div className="flex gap-2" aria-label="Rating">
                      {[1, 2, 3, 4, 5].map((star) => (
                        <button
                          key={star}
                          type="button"
                          aria-label={`Rate ${star} star${star === 1 ? "" : "s"}`}
                          onClick={() => setRating(star)}
                          className={`p-1 rounded-full transition-colors ${rating >= star ? 'text-yellow-400' : 'text-gray-300 hover:text-yellow-200'}`}
                        >
                          <Star className={`w-5 h-5 ${rating >= star ? 'fill-current' : ''}`} />
                        </button>
                      ))}
                    </div>
                    <div className="flex w-full gap-2 items-center">
                      <textarea
                        className="flex-grow pl-3 pr-3 py-1.5 bg-[var(--bg-primary)] border border-[var(--border)] rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-[var(--brand)] resize-none"
                        placeholder="Anything we could have done better?"
                        rows={1}
                        value={feedbackComment}
                        onChange={(e) => setFeedbackComment(e.target.value)}
                      />
                      <button
                        onClick={async () => {
                          try {
                            await postCustomerFeedback(ticketId, { rating, comment: feedbackComment });
                            setFeedbackSubmitted(true);
                            setLocalError(null);
                            await invalidateTicketQueries();
                          } catch (err) {
                            setLocalError(replyError(err));
                          }
                        }}
                        disabled={rating === 0}
                        className="px-4 py-1.5 bg-[var(--brand)] text-white rounded-xl text-xs font-medium hover:opacity-95 transition disabled:opacity-50 shrink-0"
                      >
                        Submit
                      </button>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          await declineCustomerFeedback(ticketId);
                          setFeedbackDeclined(true);
                          setLocalError(null);
                          await invalidateTicketQueries();
                        } catch (err) {
                          setLocalError(replyError(err));
                        }
                      }}
                      className="text-[10px] font-semibold text-[var(--fg-muted)] underline-offset-2 hover:underline"
                    >
                      Skip feedback
                    </button>
                    {localError && (
                      <p className="text-[10px] text-red-500 font-semibold">{localError}</p>
                    )}
                  </div>
                </div>
              )}

              {(feedbackSubmitted || detail.has_feedback) && (
                <div className="rounded-3xl border border-emerald-100 bg-emerald-50/80 p-4 text-center text-emerald-950 shadow-sm">
                  <p className="font-medium text-base">Thank you for your feedback!</p>
                  <p className="text-xs text-emerald-700 mt-0.5">Your rating helps us improve our support.</p>
                </div>
              )}

              {detail.safe_status_code === "closed" && (
                <div className="bg-red-50 border border-red-200 text-red-700 text-xs px-4 py-3 rounded-2xl shrink-0 font-medium">
                  This ticket is closed and can no longer receive replies.
                </div>
              )}

              {messagesQuery.isLoading && (
                <div className="rounded-2xl border border-[var(--border)] bg-[var(--bg-secondary)] px-4 py-3 text-xs font-medium text-[var(--fg-muted)]">
                  Loading conversation history…
                </div>
              )}

              {messagesQuery.isError && (
                <div className="rounded-2xl border border-amber-500/20 bg-amber-500/5 px-4 py-3 text-xs font-medium text-amber-600">
                  Ticket details are available, but conversation history could not load yet. We’ll keep trying.
                </div>
              )}

              <ChatShell
                events={adaptedEvents}
                authScope="customer"
                ticketId={ticketId}
                online={hasAssignedAgent && supportOnline}
                presenceLabel={supportStatusLabel}
                statusLabel={supportStatusLabel}
                subtitles={supportSubtitles}
                isTyping={supportIsTyping}
                typingLabel="Support"
                composerPlaceholder={detail.can_reply ? "Type a message..." : "Replies are locked"}
                onSubmit={handleComposerSubmit}
                disabled={!detail.can_reply}
                onTypingChange={handleTypingChange}
              />
            </div>

            {/* Collapsible Sidebar Details Panel */}
            <aside className="flex flex-col bg-[var(--bg-secondary)] border border-[var(--border)] rounded-3xl overflow-hidden shadow-sm h-fit">
              <button
                className="px-6 py-4 flex items-center justify-between border-b border-[var(--border)] hover:bg-[var(--bg-hover)] transition"
                onClick={() => setDetailsOpen(!detailsOpen)}
              >
                <span className="text-sm font-bold text-[var(--fg-primary)]">Request Details</span>
                {detailsOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </button>

              {detailsOpen && (
                <div className="p-6 space-y-5">
                  <div>
                    <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--fg-muted)]">Ticket Status</span>
                    <div className="mt-1">
                      <span className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold border ${getStatusColorClass(detail.safe_status_code)}`}>
                        {getFriendlyStatus(detail.safe_status_code)}
                      </span>
                    </div>
                  </div>

                  <div className="border-t border-[var(--border)] pt-4 space-y-3 text-xs text-[var(--fg-muted)]">
                    <div className="flex justify-between items-center">
                      <span className="font-medium">Ticket ID</span>
                      <span className="font-mono text-[var(--fg-primary)] select-all">{detail.ticket_number}</span>
                    </div>
                    <div className="flex justify-between items-center">
                      <span className="font-medium">Category</span>
                      <span className="font-semibold text-[var(--fg-primary)]">{detail.safe_category_label}</span>
                    </div>
                    <div className="flex justify-between items-center">
                      <span className="font-medium">Opened</span>
                      <span className="font-semibold text-[var(--fg-primary)]">{formatDate(detail.created_at)}</span>
                    </div>
                    <div className="flex justify-between items-center">
                      <span className="font-medium">Last Activity</span>
                      <span className="font-semibold text-[var(--fg-primary)]">{timeAgo(detail.updated_at)}</span>
                    </div>
                  </div>
                </div>
              )}
            </aside>
          </div>
        )}
      </div>
    </main>
  );
}
