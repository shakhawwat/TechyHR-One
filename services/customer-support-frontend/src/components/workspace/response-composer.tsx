"use client";

import { useEffect, useState } from "react";
import { CheckCircle, Send, Save, Trash, AlertTriangle, FileWarning, ShieldAlert } from "lucide-react";
import type { WorkspaceResponseWorkflow } from "@/types/domain";
import {
  createResponseDraft,
  updateResponseDraft,
  validateResponseDraft,
  discardResponseDraft,
  sendResponseDraft,
} from "@/lib/api/client";

import { isApiError, type ApiError } from "@/lib/api/errors";

type ValidationErrorDetail = {
  code?: string;
  message?: string;
};

function validationErrorsFrom(error: ApiError): ValidationErrorDetail[] {
  const details = error.details;
  if (!details || typeof details !== "object" || !("errors" in details)) {
    return [];
  }
  const errors = (details as { errors?: unknown }).errors;
  if (!Array.isArray(errors)) return [];
  return errors.filter((item): item is ValidationErrorDetail => {
    return item !== null && typeof item === "object";
  });
}

function reportUnexpectedComposerError(error: unknown) {
  if (!isApiError(error)) {
    console.error("Unexpected response composer error", error);
  }
}

export function ResponseComposer({
  ticketId,
  workflow,
  onDraftChanged,
  onTypingChanged,
}: {
  ticketId: string;
  workflow: WorkspaceResponseWorkflow;
  onDraftChanged: () => void;
  onTypingChanged?: (isTyping: boolean) => void;
}) {
  const [text, setText] = useState<string>(workflow.active_draft?.current_text || workflow.ai_suggestion || "");
  const [isSaving, setIsSaving] = useState(false);
  const [isValidating, setIsValidating] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [isDiscarding, setIsDiscarding] = useState(false);
  const [composerError, setComposerError] = useState<ApiError | string | null>(null);

  const hasDraft = !!workflow.active_draft;

  useEffect(() => {
    return () => onTypingChanged?.(false);
  }, [onTypingChanged]);

  let validationAlert = null;
  if (workflow.send_block_reason) {
    if (workflow.send_block_reason.includes("Approval")) {
      validationAlert = (
        <div className="bg-orange-500/10 border-l-4 border-orange-500 p-3 mb-4 rounded text-sm text-orange-200 flex gap-2">
          <AlertTriangle className="w-5 h-5 text-orange-500 flex-shrink-0" />
          <div>
            <strong>Approval Required:</strong> This response requires supervisor approval before it can be sent.
          </div>
        </div>
      );
    } else if (workflow.validation && !workflow.validation.allowed) {
      validationAlert = (
        <div className="bg-red-500/10 border-l-4 border-red-500 p-3 mb-4 rounded text-sm text-red-200 flex gap-2">
          <ShieldAlert className="w-5 h-5 text-red-500 flex-shrink-0" />
          <div>
            <strong>Safety Block:</strong> {workflow.send_block_reason}
            <ul className="list-disc ml-5 mt-1">
              {workflow.validation.reason_codes.map((code: string) => (
                <li key={code}>{code}</li>
              ))}
            </ul>
          </div>
        </div>
      );
    } else {
      validationAlert = (
        <div className="bg-red-500/10 border-l-4 border-red-500 p-3 mb-4 rounded text-sm text-red-200 flex gap-2">
          <FileWarning className="w-5 h-5 text-red-500 flex-shrink-0" />
          <div>
            <strong>Blocked:</strong> {workflow.send_block_reason}
          </div>
        </div>
      );
    }
  } else if (workflow.validation && workflow.validation.allowed) {
    validationAlert = (
      <div className="bg-emerald-500/10 border-l-4 border-emerald-500 p-3 mb-4 rounded text-sm text-emerald-200 flex gap-2 items-center">
        <CheckCircle className="w-5 h-5 text-emerald-500 flex-shrink-0" />
        <span>Draft passed safety validation.</span>
      </div>
    );
  }

  const isBlocked = !!workflow.send_block_reason && text.trim() === (workflow.active_draft?.current_text || workflow.ai_suggestion || "").trim();

  const handleSave = async () => {
    const trimmed = text.trim();
    if (!trimmed) {
      setComposerError("Enter a response before saving or sending.");
      return;
    }
    setIsSaving(true);
    setComposerError(null);
    try {
      if (hasDraft) {
        await updateResponseDraft(ticketId, workflow.active_draft!.id, {
          current_text: trimmed,
          expected_version: workflow.active_draft!.version,
        });
      } else {
        await createResponseDraft(ticketId, {
          current_text: trimmed,
          source_agent_run_id: null,
        });
      }
      onDraftChanged();
    } catch (e) {
      reportUnexpectedComposerError(e);
      if (isApiError(e)) {
        setComposerError(e);
      } else {
        setComposerError("Failed to save draft.");
      }
    } finally {
      setIsSaving(false);
    }
  };

  const handleValidate = async () => {
    if (!hasDraft) return;
    setIsValidating(true);
    setComposerError(null);
    try {
      await validateResponseDraft(ticketId, workflow.active_draft!.id);
      onDraftChanged();
    } catch (e) {
      reportUnexpectedComposerError(e);
      if (isApiError(e)) {
        setComposerError(e);
      } else {
        setComposerError("Validation failed.");
      }
    } finally {
      setIsValidating(false);
    }
  };

  const handleDiscard = async () => {
    if (!hasDraft) {
      setText("");
      onTypingChanged?.(false);
      setComposerError(null);
      return;
    }
    setIsDiscarding(true);
    setComposerError(null);
    try {
      await discardResponseDraft(ticketId, workflow.active_draft!.id);
      setText("");
      onTypingChanged?.(false);
      onDraftChanged();
    } catch (e) {
      reportUnexpectedComposerError(e);
      if (isApiError(e)) {
        setComposerError(e);
      } else {
        setComposerError("Failed to discard draft.");
      }
    } finally {
      setIsDiscarding(false);
    }
  };

  const handleSend = async () => {
    const trimmed = text.trim();
    if (!trimmed) {
      setComposerError("Cannot send an empty message.");
      return;
    }
    if (isSending || isBlocked) return;

    setIsSending(true);
    setComposerError(null);
    try {
      let currentDraftId = workflow.active_draft?.id;
      let currentVersion = workflow.active_draft?.version ?? 1;

      if (hasDraft) {
        const res = await updateResponseDraft(ticketId, currentDraftId!, {
          current_text: trimmed,
          expected_version: currentVersion,
        });
        currentVersion = res.version;
      } else {
        const res = await createResponseDraft(ticketId, {
          current_text: trimmed,
          source_agent_run_id: null,
        });
        currentDraftId = res.id;
        currentVersion = res.version;
      }

      await sendResponseDraft(ticketId, currentDraftId!, {
        expected_version: currentVersion,
      });

      setText("");
      onTypingChanged?.(false);
      onDraftChanged();
    } catch (e) {
      reportUnexpectedComposerError(e);
      if (isApiError(e)) {
        setComposerError(e);
      } else {
        setComposerError("Failed to send message.");
      }
    } finally {
      setIsSending(false);
    }
  };

  return (
    <div className="flex flex-col h-full bg-[var(--bg-secondary)] border border-[var(--border)] rounded overflow-hidden">
      <div className="bg-[var(--bg-tertiary)] border-b border-[var(--border)] px-4 py-2 flex items-center justify-between">
        <h3 className="font-semibold text-sm">Response Composer</h3>
        <div className="flex gap-2">
          <span className="text-xs text-[var(--fg-muted)] px-2 py-1 rounded bg-[var(--bg-primary)]">
            {hasDraft ? `Draft v${workflow.active_draft!.version}` : "New Draft"}
          </span>
        </div>
      </div>

      <div className="p-4 flex-grow flex flex-col">
        {validationAlert}

        {composerError && (
          <div className="bg-red-500/10 border-l-4 border-red-500 p-3 mb-4 rounded text-sm text-red-700 dark:text-red-200 flex gap-2">
            <AlertTriangle className="w-5 h-5 text-red-500 flex-shrink-0" />
            <div>
              <strong>Error:</strong>{" "}
              {typeof composerError === "string" ? composerError : composerError.message}
              {typeof composerError !== "string" && validationErrorsFrom(composerError).length > 0 && (
                <ul className="list-disc ml-5 mt-1">
                  {validationErrorsFrom(composerError).map((err, i) => (
                    <li key={i}>{err.message || err.code || String(err)}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}

        <textarea
          className="w-full flex-grow p-3 bg-[var(--bg-primary)] border border-[var(--border)] rounded text-sm focus:outline-none focus:ring-1 focus:ring-[var(--accent)] resize-none"
          placeholder="Type a response to the customer..."
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            onTypingChanged?.(e.target.value.trim().length > 0);
          }}
          disabled={isSending}
        />
      </div>

      <div className="bg-[var(--bg-tertiary)] border-t border-[var(--border)] px-4 py-3 flex items-center justify-between flex-wrap gap-2">
        <div>
          {hasDraft && (
            <button
              onClick={handleDiscard}
              disabled={isDiscarding || isSending}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-red-400 hover:text-red-300 hover:bg-red-400/10 rounded transition-colors disabled:opacity-50"
            >
              <Trash className="w-3.5 h-3.5" />
              Discard
            </button>
          )}
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {workflow.ai_suggestion && text !== workflow.ai_suggestion && (
            <button
              onClick={() => {
                setText(workflow.ai_suggestion!);
                onTypingChanged?.(true);
              }}
              disabled={isSending}
              className="px-3 py-1.5 text-xs font-medium text-[var(--accent)] hover:bg-[var(--accent)]/10 rounded transition-colors border border-[var(--accent)]/30"
            >
              Use AI suggestion
            </button>
          )}

          {workflow.can_validate && hasDraft && (
            <button
              onClick={handleValidate}
              disabled={isValidating || isSending}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-[var(--accent)] hover:bg-[var(--accent)]/10 rounded transition-colors disabled:opacity-50 border border-[var(--accent)]/30"
            >
              <ShieldAlert className="w-3.5 h-3.5" />
              {isValidating ? "Validating..." : "Validate Safety"}
            </button>
          )}

          <button
            onClick={handleSave}
            disabled={isSaving || isSending || !text.trim()}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-[var(--fg-primary)] hover:bg-[var(--bg-hover)] rounded transition-colors disabled:opacity-50 border border-[var(--border)]"
          >
            <Save className="w-3.5 h-3.5" />
            {isSaving ? "Saving..." : "Save Draft"}
          </button>

          <button
            onClick={handleSend}
            disabled={isSending || !text.trim() || isBlocked}
            className="flex items-center gap-1.5 px-4 py-1.5 text-xs font-bold text-white bg-emerald-600 hover:bg-emerald-500 rounded transition-colors disabled:opacity-50 disabled:bg-emerald-800"
          >
            <Send className="w-3.5 h-3.5" />
            {isSending ? "Sending..." : "Send to Customer"}
          </button>
        </div>
      </div>
    </div>
  );
}
