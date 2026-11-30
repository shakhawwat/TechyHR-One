"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pencil, Loader2, Send } from "lucide-react";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { useToast } from "@/components/ui/toast";
import type { TicketInternalNote } from "@/types/domain";

// ---------------------------------------------------------------------------
// Create / edit composer
// ---------------------------------------------------------------------------

interface NoteComposerProps {
  ticketId: string;
  existingNote?: TicketInternalNote;
  onSuccess?: () => void;
  onCancel?: () => void;
}

export function InternalNoteComposer({
  ticketId,
  existingNote,
  onSuccess,
  onCancel,
}: NoteComposerProps) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [body, setBody] = useState(existingNote?.body ?? "");

  const isEdit = Boolean(existingNote);
  const url = isEdit
    ? `/tickets/${ticketId}/internal-notes/${existingNote!.id}`
    : `/tickets/${ticketId}/internal-notes`;

  const mutation = useMutation({
    mutationFn: () =>
      apiRequest<TicketInternalNote>(url, {
        method: isEdit ? "PATCH" : "POST",
        body: { body },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["workspace", ticketId] });
      toast({
        tone: "success",
        title: isEdit ? "Note updated" : "Note added",
        detail: isEdit
          ? "The internal note has been updated."
          : "The internal note has been saved.",
      });
      setBody("");
      onSuccess?.();
    },
    onError: (error) => {
      const msg = isApiError(error) ? error.message : "Note could not be saved.";
      toast({ tone: "error", title: "Failed to save note", detail: msg });
    },
  });

  const canSubmit = body.trim().length > 0 && body.trim().length <= 4000;

  return (
    <div className="space-y-2" data-testid="note-composer">
      <textarea
        id={`note-composer-${existingNote?.id ?? "new"}`}
        className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface-2)] text-[var(--foreground)] px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-[var(--accent)] min-h-[90px] resize-y placeholder:text-[var(--muted)]"
        placeholder="Write an internal note… (not visible to customers)"
        value={body}
        onChange={(e) => setBody(e.target.value)}
        maxLength={4000}
        disabled={mutation.isPending}
        aria-label="Internal note body"
      />
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-muted">{body.length}/4000 characters</span>
        <div className="flex gap-2">
          {onCancel && (
            <button
              type="button"
              className="button-secondary text-sm"
              onClick={onCancel}
              disabled={mutation.isPending}
            >
              Cancel
            </button>
          )}
          <button
            type="button"
            id={`note-submit-${existingNote?.id ?? "new"}`}
            className="button-primary flex items-center gap-2 text-sm"
            disabled={!canSubmit || mutation.isPending}
            onClick={() => mutation.mutate()}
          >
            {mutation.isPending ? (
              <Loader2 size={14} className="animate-spin" />
            ) : isEdit ? (
              <Pencil size={14} />
            ) : (
              <Send size={14} />
            )}
            {isEdit ? "Save changes" : "Add note"}
          </button>
        </div>
      </div>
    </div>
  );
}
