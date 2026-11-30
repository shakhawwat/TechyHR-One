import { ConversationHistory } from "./conversation-history";
import { ChatHeader } from "./chat-header";
import { ChatComposer } from "./chat-composer";
import type { ConversationEvent } from "./chat-types";

interface ChatShellProps {
  events: ConversationEvent[];
  authScope: "staff" | "customer";
  ticketId: string;
  online: boolean;
  presenceLabel: string;
  statusLabel?: string;
  subtitles?: string[];
  isTyping: boolean;
  typingLabel: string;
  composerPlaceholder?: string;
  onSubmit: (text: string, attachments: unknown[]) => Promise<void>;
  aiSuggestion?: string | null;
  onSaveDraft?: (text: string) => Promise<void>;
  draftText?: string;
  headerActions?: React.ReactNode;
  disabled?: boolean;
  onTypingChange?: (text: string) => void;
}

export function ChatShell({
  events,
  authScope,
  ticketId,
  online,
  presenceLabel,
  statusLabel,
  subtitles,
  isTyping,
  typingLabel,
  composerPlaceholder,
  onSubmit,
  aiSuggestion,
  onSaveDraft,
  draftText,
  headerActions,
  disabled = false,
  onTypingChange,
}: ChatShellProps) {
  return (
    <div className="flex min-h-[34rem] flex-col overflow-hidden rounded-3xl border border-[var(--border)] bg-[var(--bg-secondary)] shadow-sm lg:h-[clamp(34rem,calc(100vh-15rem),46rem)]">
      <div className="flex shrink-0 items-center justify-between bg-[var(--bg-tertiary)] pr-6">
        <div className="flex-grow">
          <ChatHeader
            online={online}
            presenceLabel={presenceLabel}
            statusLabel={statusLabel}
            subtitles={subtitles}
            authScope={authScope}
          />
        </div>
        {headerActions}
      </div>

      <div className="flex min-h-0 flex-1 flex-col gap-4 bg-[var(--bg-primary)] p-3 sm:p-4">
        <ConversationHistory
          events={events}
          authScope={authScope}
          isTyping={isTyping}
          typingLabel={typingLabel}
        />

        <div className="shrink-0 rounded-2xl border border-[var(--border)] bg-[var(--bg-tertiary)] p-3 sm:p-4">
          <ChatComposer
            placeholder={composerPlaceholder}
            authScope={authScope}
            ticketId={ticketId}
            onSubmit={onSubmit}
            aiSuggestion={aiSuggestion}
            onSaveDraft={onSaveDraft}
            draftText={draftText}
            disabled={disabled}
            onTypingChange={onTypingChange}
          />
        </div>
      </div>
    </div>
  );
}
