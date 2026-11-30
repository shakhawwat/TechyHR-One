import { useRef, useEffect } from "react";
import { MessageBubble } from "./message-bubble";
import { SystemMessage } from "./system-message";
import { TypingIndicator } from "./typing-indicator";
import type { ConversationEvent } from "./chat-types";

interface ConversationHistoryProps {
  events: ConversationEvent[];
  authScope: "staff" | "customer";
  isTyping: boolean;
  typingLabel: string;
}

export function ConversationHistory({
  events,
  authScope,
  isTyping,
  typingLabel,
}: ConversationHistoryProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  // Part 15: Scroll behavior
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    // Check if user is near the bottom
    const threshold = 100;
    const isNearBottom =
      el.scrollHeight - el.scrollTop - el.clientHeight <= threshold;

    if (isNearBottom) {
      el.scrollTop = el.scrollHeight;
    }
  }, [events, isTyping]);

  return (
    <div
      ref={containerRef}
      className="min-h-0 flex-1 space-y-4 overflow-y-auto rounded-2xl border border-[var(--border)] bg-[var(--bg-primary)] p-4 sm:p-6"
    >
      {events.length === 0 ? (
        <p className="text-sm text-[var(--fg-muted)] text-center py-6">No messages yet.</p>
      ) : (
        events.map((event) => {
          if (event.kind === "system") {
            return <SystemMessage key={event.id} text={event.text} />;
          }
          return <MessageBubble key={event.id} event={event} authScope={authScope} />;
        })
      )}
      <TypingIndicator isTyping={isTyping} label={typingLabel} />
    </div>
  );
}
