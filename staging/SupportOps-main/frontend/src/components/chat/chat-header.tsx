import { PresenceIndicator } from "./presence-indicator";

interface ChatHeaderProps {
  online: boolean;
  presenceLabel: string;
  statusLabel?: string;
  subtitles?: string[];
  authScope?: "staff" | "customer";
}

export function ChatHeader({ online, presenceLabel, statusLabel, subtitles, authScope }: ChatHeaderProps) {
  const label = statusLabel ?? (authScope
    ? (authScope === "customer"
        ? (online ? "Support online" : "Support presence unavailable")
        : (online ? "Customer online" : "Customer offline"))
    : presenceLabel);

  return (
    <div className="bg-[var(--bg-tertiary)] border-b border-[var(--border)] px-6 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
      <div className="flex items-center gap-3">
        <PresenceIndicator online={online} label={label} />
      </div>
      {subtitles && subtitles.length > 0 && (
        <div className="flex flex-wrap gap-x-2 gap-y-1 text-xs text-[var(--fg-muted)]">
          {subtitles.map((sub, i) => (
            <span key={i}>
              {i > 0 && <span className="mr-2">·</span>}
              {sub}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
