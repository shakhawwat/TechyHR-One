"use client";

import { useState } from "react";
import { Pencil, ChevronDown, ChevronUp } from "lucide-react";
import { formatDate } from "@/lib/utils";
import { InternalNoteComposer } from "./internal-note-composer";
import type { TicketInternalNote } from "@/types/domain";

// ---------------------------------------------------------------------------
// Single note card
// ---------------------------------------------------------------------------

function NoteCard({
  note,
  ticketId,
  canEdit,
}: {
  note: TicketInternalNote;
  ticketId: string;
  canEdit: boolean;
}) {
  const [editing, setEditing] = useState(false);

  return (
    <article
      className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-4"
      data-testid="internal-note-card"
    >
      <div className="mb-2 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-[var(--accent)] text-xs font-bold text-white">
            {note.author_name.slice(0, 1).toUpperCase()}
          </span>
          <div>
            <p className="text-sm font-semibold leading-none">{note.author_name}</p>
            <p className="mt-0.5 text-xs capitalize text-muted">
              {note.author_role.replace(/_/g, " ")}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs text-muted">
          {note.is_edited && (
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-amber-800 dark:bg-amber-950 dark:text-amber-300">
              edited
            </span>
          )}
          <time dateTime={note.created_at}>{formatDate(note.created_at)}</time>
          {canEdit && !editing && (
            <button
              id={`edit-note-${note.id}`}
              aria-label="Edit note"
              className="icon-button"
              onClick={() => setEditing(true)}
            >
              <Pencil size={13} />
            </button>
          )}
        </div>
      </div>
      {editing ? (
        <InternalNoteComposer
          ticketId={ticketId}
          existingNote={note}
          onSuccess={() => setEditing(false)}
          onCancel={() => setEditing(false)}
        />
      ) : (
        <p className="whitespace-pre-wrap text-[var(--foreground)] text-sm leading-relaxed">{note.body}</p>
      )}
    </article>
  );
}

// ---------------------------------------------------------------------------
// Note list panel
// ---------------------------------------------------------------------------

interface InternalNoteListProps {
  notes: TicketInternalNote[];
  ticketId: string;
  canAdd: boolean;
  canEditOwn: boolean;
  currentUserId?: string;
}

export function InternalNoteList({
  notes,
  ticketId,
  canAdd,
  canEditOwn,
  currentUserId,
}: InternalNoteListProps) {
  const [composerOpen, setComposerOpen] = useState(false);
  const [showAll, setShowAll] = useState(false);

  const PREVIEW_COUNT = 3;
  const visible = showAll ? notes : notes.slice(0, PREVIEW_COUNT);
  const hasMore = notes.length > PREVIEW_COUNT;

  return (
    <div className="space-y-3" data-testid="internal-note-list">
      {notes.length === 0 && !composerOpen && (
        <p className="py-3 text-sm text-muted">No internal notes yet.</p>
      )}

      {visible.map((note) => (
        <NoteCard
          key={note.id}
          note={note}
          ticketId={ticketId}
          canEdit={canEditOwn && note.author_id === currentUserId}
        />
      ))}

      {hasMore && (
        <button
          className="flex w-full items-center justify-center gap-1 text-xs text-muted hover:text-[var(--foreground)]"
          onClick={() => setShowAll((v) => !v)}
        >
          {showAll ? (
            <>
              <ChevronUp size={13} /> Show fewer
            </>
          ) : (
            <>
              <ChevronDown size={13} /> Show {notes.length - PREVIEW_COUNT} more
            </>
          )}
        </button>
      )}

      {canAdd && (
        <>
          {composerOpen ? (
            <InternalNoteComposer
              ticketId={ticketId}
              onSuccess={() => setComposerOpen(false)}
              onCancel={() => setComposerOpen(false)}
            />
          ) : (
            <button
              id="add-internal-note-btn"
              className="button-secondary w-full justify-center text-sm"
              onClick={() => setComposerOpen(true)}
            >
              + Add internal note
            </button>
          )}
        </>
      )}
    </div>
  );
}
