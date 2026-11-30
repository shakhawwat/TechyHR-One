import { useState, useRef, FormEvent, KeyboardEvent } from "react";
import { Send, ImagePlus, X, Sparkles, Save } from "lucide-react";
import { AuthenticatedImageAttachment } from "@/components/workspace/authenticated-image";
import { uploadFile } from "@/lib/api/client";

interface ChatComposerProps {
  placeholder?: string;
  authScope: "staff" | "customer";
  ticketId: string;
  onSubmit: (text: string, attachments: unknown[]) => Promise<void>;
  aiSuggestion?: string | null;
  onSaveDraft?: (text: string) => Promise<void>;
  draftText?: string;
  disabled?: boolean;
  onTypingChange?: (text: string) => void;
}

export function ChatComposer({
  placeholder = "Type a message...",
  authScope,
  ticketId,
  onSubmit,
  aiSuggestion,
  onSaveDraft,
  draftText = "",
  disabled = false,
  onTypingChange,
}: ChatComposerProps) {
  const [text, setText] = useState(draftText);
  const [prevDraftText, setPrevDraftText] = useState(draftText);
  const [attachments, setAttachments] = useState<{
    storage_key: string;
    file_name: string;
    content_type: string;
    file_size_bytes: number;
    preview_url?: string;
  }[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Sync state from props safely without useEffect
  if (draftText !== prevDraftText) {
    setText(draftText);
    setPrevDraftText(draftText);
  }

  // Part 8: Customer-safe message validation
  const validateMessage = (messageText: string): string | null => {
    const cleanedText = messageText.trim();
    if (!cleanedText) return null;

    const lower = cleanedText.toLowerCase();
    const matches = [];
    if (cleanedText.includes("TKT-")) matches.push("Ticket IDs (e.g. TKT-...)");
    if (lower.includes("policy reference:")) matches.push("Policy references");
    if (lower.includes("version 1") || lower.includes("version 2") || lower.includes("version 3")) matches.push("Guidance versions");
    if (lower.includes("guidance")) matches.push("Guidance keywords");
    if (lower.includes("trace id")) matches.push("Trace IDs");
    if (lower.includes("agent run")) matches.push("Agent run metadata");
    if (lower.includes("routing confidence")) matches.push("Routing confidence indicators");
    if (lower.includes("internal recommendation")) matches.push("Internal recommendation markers");

    if (matches.length > 0) {
      return `Message contains internal metadata patterns: ${matches.join(", ")}. Please rewrite to be customer-safe.`;
    }
    return null;
  };

  const handleSend = async () => {
    const trimmed = text.trim();
    if (!trimmed && attachments.length === 0) return;

    if (authScope === "staff") {
      const validationError = validateMessage(trimmed);
      if (validationError) {
        setError(validationError);
        return;
      }
    }

    try {
      setError(null);
      await onSubmit(trimmed, attachments);
      setText("");
      setAttachments([]);
    } catch (err: unknown) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to send message.");
      }
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void handleSend();
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void handleSend();
    }
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setIsUploading(true);
    setError(null);
    const localUrl = URL.createObjectURL(file);

    try {
      const data = await uploadFile(file, authScope, ticketId);

      setAttachments((prev) => [
        ...prev,
        {
          storage_key: data.storage_key,
          file_name: file.name,
          content_type: file.type,
          file_size_bytes: file.size,
          preview_url: localUrl,
        },
      ]);
    } catch {
      URL.revokeObjectURL(localUrl);
      setError("Failed to upload attachment.");
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  return (
    <div className="flex flex-col gap-2">
      {attachments.length > 0 && (
        <div className="flex gap-2 pb-2 overflow-x-auto">
          {attachments.map((att) => (
            <div key={att.storage_key} className="relative group shrink-0">
              <AuthenticatedImageAttachment
                storageKey={att.storage_key}
                fileName={att.file_name}
                authScope={authScope}
                previewUrl={att.preview_url}
              />
              <button
                type="button"
                onClick={() => {
                  if (att.preview_url) URL.revokeObjectURL(att.preview_url);
                  setAttachments(attachments.filter((a) => a.storage_key !== att.storage_key));
                }}
                className="absolute -top-2 -right-2 bg-red-500 text-white rounded-full p-0.5 opacity-0 group-hover:opacity-100 transition-opacity"
              >
                <X className="w-3 h-3" />
              </button>
            </div>
          ))}
        </div>
      )}

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2 rounded-xl">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="flex gap-2 items-end">
        <input
          type="file"
          id={`file-upload-${authScope}`}
          className="hidden"
          ref={fileInputRef}
          onChange={handleFileChange}
          accept="image/*"
        />
        <button
          type="button"
          disabled={disabled || isUploading}
          onClick={() => fileInputRef.current?.click()}
          className="p-2.5 rounded-full hover:bg-[var(--bg-hover)] text-[var(--fg-muted)] border border-[var(--border)] shrink-0 transition"
          title="Attach image"
        >
          <ImagePlus className="w-4 h-4" />
        </button>

        <div className="flex-grow relative">
          <textarea
            rows={1}
            value={text}
            onChange={(e) => {
              const val = e.target.value;
              setText(val);
              if (error) setError(null);
              if (onTypingChange) onTypingChange(val);
            }}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            disabled={disabled}
            aria-label={authScope === "customer" ? "Send a follow-up" : "Send a message"}
            className="w-full pl-4 pr-10 py-3 bg-[var(--bg-primary)] border border-[var(--border)] rounded-2xl text-sm focus:outline-none focus:ring-1 focus:ring-[var(--brand)] resize-none max-h-32"
          />
        </div>

        <div className="flex gap-1.5 shrink-0">
          {authScope === "staff" && aiSuggestion && (
            <button
              type="button"
              disabled={disabled}
              onClick={() => {
                // Part 7: Clean/validate before inserting suggested reply
                const cleaned = cleanMessageBody(aiSuggestion);
                setText(cleaned);
              }}
              className="p-2.5 rounded-full bg-purple-500/10 text-purple-700 hover:bg-purple-500/20 border border-purple-500/20 transition"
              title="Insert customer-safe AI suggestion"
            >
              <Sparkles className="w-4 h-4" />
            </button>
          )}

          {authScope === "staff" && onSaveDraft && (
            <button
              type="button"
              disabled={disabled}
              onClick={() => onSaveDraft(text)}
              className="p-2.5 rounded-full hover:bg-[var(--bg-hover)] text-[var(--fg-muted)] border border-[var(--border)] transition"
              aria-label="Save draft"
              title="Save Draft"
            >
              <Save className="w-4 h-4" />
            </button>
          )}

          <button
            type="submit"
            disabled={disabled || (!text.trim() && attachments.length === 0) || isUploading}
            aria-label={authScope === "customer" ? "Send follow-up" : "Send to Customer"}
            className="p-2.5 rounded-full bg-[var(--brand)] text-white hover:opacity-90 disabled:opacity-50 transition shrink-0"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </form>
    </div>
  );
}

function cleanMessageBody(body: string): string {
  if (!body) return "";
  const lines = body.split("\n");
  const filtered = lines.filter((line) => {
    const l = line.toLowerCase();
    if (line.includes("TKT-")) return false;
    if (l.includes("policy reference:")) return false;
    if (l.includes("guidance")) return false;
    if (l.includes("version 1") || l.includes("version 2") || l.includes("version 3")) return false;
    if (l.includes("trace id") || l.includes("agent run")) return false;
    if (l.includes("routing confidence")) return false;
    if (l.includes("internal recommendation")) return false;
    return true;
  });
  return filtered.join("\n").trim();
}
