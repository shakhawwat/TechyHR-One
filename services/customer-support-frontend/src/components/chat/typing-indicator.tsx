interface TypingIndicatorProps {
  isTyping: boolean;
  label: string;
}

export function TypingIndicator({ isTyping, label }: TypingIndicatorProps) {
  if (!isTyping) return null;
  return (
    <p className="text-xs text-[var(--brand)] animate-pulse pl-1">
      {label} is typing…
    </p>
  );
}
