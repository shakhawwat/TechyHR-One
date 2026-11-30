import { BrainCircuit, User } from "lucide-react";
import { AttachmentMessage } from "./attachment-message";
import { MessageReceipt } from "./message-receipt";
import { timeAgo } from "@/lib/utils";
import type { ConversationEvent } from "./chat-types";

interface MessageBubbleProps {
  event: Extract<ConversationEvent, { kind: "message" }>;
  authScope: "staff" | "customer";
}

export function MessageBubble({ event, authScope }: MessageBubbleProps) {
  const isCustomer = event.authorType === "customer";
  const isAI = event.authorType === "support_ai";

  // Attachment-only message handling:
  // - body contains non-whitespace text -> render bubble
  // - attachments exist -> render attachments
  // - body empty and attachments exist -> render attachment only
  // - body empty and no attachments -> omit malformed event quietly
  const hasBody = event.body && event.body.trim().length > 0;
  const hasAttachments = event.attachments && event.attachments.length > 0;

  if (!hasBody && !hasAttachments) {
    return null;
  }

  return (
    <article
      className={`flex flex-col max-w-[75%] ${
        isCustomer ? "ml-auto items-end" : "mr-auto items-start"
      }`}
    >
      {!isCustomer && (
        <div className="flex items-center gap-1.5 mb-1 px-1">
          {isAI ? (
            <div className="flex items-center gap-1 text-xs font-bold text-purple-600 dark:text-purple-400">
              <BrainCircuit size={12} />
              <span>SupGent AI</span>
            </div>
          ) : (
            <div className="flex flex-col">
              <div className="flex items-center gap-1 text-xs font-bold text-[var(--fg-primary)]">
                <User size={12} className="text-gray-500" />
                <span>{event.authorName}</span>
              </div>
              {event.authorRole && (
                <span className="text-[10px] text-[var(--fg-muted)] ml-4 leading-none">
                  {event.authorRole}
                </span>
              )}
            </div>
          )}
        </div>
      )}

      {hasBody && (
        <div
          className={`rounded-2xl px-4 py-2.5 text-sm leading-relaxed shadow-sm ${
            isCustomer
              ? "bg-[var(--chat-customer-bg)] text-[var(--chat-customer-fg)] font-medium"
              : isAI
              ? "bg-[var(--chat-ai-bg)] border border-[var(--chat-ai-fg)]/20 text-[var(--chat-ai-fg)]"
              : "bg-[var(--chat-agent-bg)] border border-[var(--chat-agent-fg)]/20 text-[var(--chat-agent-fg)]"
          }`}
        >
          <p className="whitespace-pre-wrap">{event.body}</p>
          {hasAttachments && (
            <AttachmentMessage attachments={event.attachments!} authScope={authScope} />
          )}
        </div>
      )}

      {!hasBody && hasAttachments && (
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface-2)] p-2">
          <AttachmentMessage attachments={event.attachments!} authScope={authScope} />
        </div>
      )}

      <div className="flex items-center gap-1.5 mt-1 text-[10px] text-[var(--fg-muted)] px-1">
        <span>{timeAgo(event.createdAt)}</span>
        <MessageReceipt deliveryState={event.deliveryState} />
      </div>
    </article>
  );
}
