interface PresenceIndicatorProps {
  online: boolean;
  label: string;
}

export function PresenceIndicator({ online, label }: PresenceIndicatorProps) {
  return (
    <div className="flex items-center gap-2">
      <span className={`h-2.5 w-2.5 rounded-full shrink-0 ${online ? "bg-emerald-500 animate-pulse" : "bg-gray-400"}`} />
      <span className="font-semibold text-[var(--fg-primary)] text-sm">
        {label}
      </span>
    </div>
  );
}
