"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { formatDate, humanize } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import type {
  KnowledgeDocument,
  KnowledgeDocumentCreate,
  KnowledgeDocumentUpdate,
  KnowledgeIngestionResponse,
  KnowledgeReadiness,
} from "@/types/domain";

function slugify(value: string) {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "") || "knowledge-document";
}

function readinessReasonLabel(reason?: string | null) {
  const labels: Record<string, string> = {
    no_active_documents: "No active knowledge documents",
    no_usable_documents: "No usable knowledge documents",
    no_usable_chunks: "No usable knowledge sections",
    not_enough_content: "Add more usable knowledge content",
  };
  if (!reason) return "Knowledge readiness is waiting for content.";
  return labels[reason] ?? (reason.includes("_") ? humanize(reason) : reason);
}

export default function MemoryPage() {
  const queryClient = useQueryClient();
  const { user, role } = useAuth();
  const effectiveRole = role ?? user?.role;
  const canManage = effectiveRole === "administrator" || effectiveRole === "supervisor";
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [error, setError] = useState<string | null>(null);

  const readiness = useQuery({
    queryKey: ["knowledge-readiness"],
    queryFn: () => apiRequest<KnowledgeReadiness>("/knowledge/readiness"),
    enabled: canManage,
    staleTime: 20_000,
  });
  const documents = useQuery({
    queryKey: ["knowledge-documents"],
    queryFn: () => apiRequest<KnowledgeDocument[]>("/knowledge/documents"),
    enabled: canManage,
    staleTime: 20_000,
  });
  const forbidden = documents.error && isApiError(documents.error) && documents.error.status === 403;

  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["knowledge-readiness"] }),
      queryClient.invalidateQueries({ queryKey: ["knowledge-documents"] }),
      queryClient.invalidateQueries({ queryKey: ["onboarding"] }),
    ]);
  };

  const createDocument = useMutation({
    mutationFn: async () => {
      const document = await apiRequest<KnowledgeDocument>("/knowledge/documents", {
        method: "POST",
        body: {
          title: title.trim(),
          slug: slugify(title),
          original_content: content.trim(),
          document_type: "faq",
          language: "en",
          mime_type: "text/plain",
          tags: ["dashboard"],
        } satisfies KnowledgeDocumentCreate,
      });
      return apiRequest<KnowledgeIngestionResponse>(`/knowledge/documents/${document.id}/ingest`, { method: "POST" });
    },
    onSuccess: async () => {
      setError(null);
      setTitle("");
      setContent("");
      await invalidate();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Knowledge document could not be created."),
  });

  const ingestDocument = useMutation({
    mutationFn: (documentId: string) => apiRequest<KnowledgeIngestionResponse>(`/knowledge/documents/${documentId}/ingest`, { method: "POST" }),
    onSuccess: async () => {
      setError(null);
      await invalidate();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Knowledge document could not be ingested."),
  });

  const archiveDocument = useMutation({
    mutationFn: (documentId: string) => apiRequest<KnowledgeDocument>(`/knowledge/documents/${documentId}/archive`, { method: "POST" }),
    onSuccess: async () => {
      setError(null);
      await invalidate();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Knowledge document could not be archived."),
  });

  const renameDocument = useMutation({
    mutationFn: ({ document, nextTitle }: { document: KnowledgeDocument; nextTitle: string }) =>
      apiRequest<KnowledgeDocument>(`/knowledge/documents/${document.id}`, {
        method: "PATCH",
        body: { title: nextTitle } satisfies KnowledgeDocumentUpdate,
      }),
    onSuccess: async () => {
      setError(null);
      await invalidate();
    },
    onError: (cause) => setError(cause instanceof Error ? cause.message : "Knowledge document could not be updated."),
  });

  return (
    <>
      <PageHeader
        eyebrow="Workspace knowledge"
        title="Knowledge"
        description="Manage the company information SupGent can use to support customers. Readiness comes from the backend."
        onRefresh={() => {
          readiness.refetch();
          documents.refetch();
        }}
      />

      {!canManage ? (
        <ErrorState title="Forbidden" detail="Knowledge management requires a Supervisor or Administrator role." />
      ) : readiness.isLoading || documents.isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : forbidden ? (
        <ErrorState title="Forbidden" detail="This account cannot access knowledge management." />
      ) : readiness.isError || documents.isError ? (
        <ErrorState title="Unable to load knowledge" detail="Knowledge management data could not be loaded." retry={() => { readiness.refetch(); documents.refetch(); }} />
      ) : (
        <div className="space-y-5">
          {error && <div role="alert" className="rounded-xl bg-red-50 p-4 text-sm text-red-800">{error}</div>}
          <section className="panel p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h2 className="text-xl font-extrabold">Knowledge readiness</h2>
                <p className="mt-2 text-sm leading-6 text-muted">{readinessReasonLabel(readiness.data?.reason)}</p>
              </div>
              <StatusBadge value={readiness.data?.ready ? "Ready" : "Not ready"} />
            </div>
            <div className="mt-5 grid gap-3 md:grid-cols-4">
              <Metric label="Active documents" value={readiness.data?.active_documents ?? 0} />
              <Metric label="Usable documents" value={readiness.data?.usable_documents ?? 0} />
              <Metric label="Usable sections" value={readiness.data?.usable_chunks ?? 0} />
              <Metric label="Processed sections" value={readiness.data?.embedded_chunks ?? 0} />
            </div>
          </section>

          <section className="panel p-5">
            <h2 className="text-lg font-extrabold">Create knowledge</h2>
            <p className="mt-1 text-sm text-muted">Add a focused policy, FAQ, or support note. SupGent will ingest it through the backend.</p>
            <div className="mt-4 grid gap-3">
              <label className="text-sm font-bold">Title<input className="field mt-2" value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Refund policy basics" /></label>
              <label className="text-sm font-bold">Content<textarea className="field mt-2 min-h-32" value={content} onChange={(event) => setContent(event.target.value)} placeholder="Write customer-safe support guidance..." /></label>
              <button className="button-primary w-fit" disabled={createDocument.isPending || title.trim().length < 2 || content.trim().length < 20} onClick={() => createDocument.mutate()}>
                {createDocument.isPending ? "Creating..." : "Create and ingest"}
              </button>
            </div>
          </section>

          {documents.data?.length === 0 ? (
            <EmptyState title="No knowledge documents yet" detail="Create a starter document to make SupGent knowledge-ready." />
          ) : (
            <section className="grid gap-4">
              {documents.data?.map((document) => (
                <KnowledgeDocumentCard
                  key={document.id}
                  document={document}
                  onIngest={() => ingestDocument.mutate(document.id)}
                  onArchive={() => archiveDocument.mutate(document.id)}
                  onRename={(nextTitle) => renameDocument.mutate({ document, nextTitle })}
                  busy={ingestDocument.isPending || archiveDocument.isPending || renameDocument.isPending}
                />
              ))}
            </section>
          )}
        </div>
      )}
    </>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return <div className="rounded-2xl bg-[var(--surface-2)] p-4"><p className="text-xs font-bold uppercase text-muted">{label}</p><p className="mt-1 text-2xl font-extrabold">{value}</p></div>;
}

function KnowledgeDocumentCard({
  document,
  onIngest,
  onArchive,
  onRename,
  busy,
}: {
  document: KnowledgeDocument;
  onIngest: () => void;
  onArchive: () => void;
  onRename: (title: string) => void;
  busy: boolean;
}) {
  const [editing, setEditing] = useState(false);
  const [nextTitle, setNextTitle] = useState(document.title);
  const chunkCount = document.chunks?.length ?? 0;

  return (
    <article className="panel p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge value={humanize(document.status)} />
            {chunkCount > 0 ? <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700">Usable content available</span> : <span className="rounded-full bg-[var(--surface-2)] px-3 py-1 text-xs font-bold text-muted">No usable sections shown</span>}
          </div>
          {editing ? (
            <label className="mt-3 block text-sm font-bold">
              Document title
              <input className="field mt-2" value={nextTitle} onChange={(event) => setNextTitle(event.target.value)} />
            </label>
          ) : (
            <h2 className="mt-3 text-xl font-extrabold">{document.title}</h2>
          )}
          <p className="mt-2 max-w-3xl text-sm leading-6 text-muted">{document.description ?? "No description provided."}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {editing ? (
            <>
              <button className="button-primary" disabled={busy || nextTitle.trim().length < 2} onClick={() => { onRename(nextTitle.trim()); setEditing(false); }}>Save title</button>
              <button className="button-secondary" disabled={busy} onClick={() => { setEditing(false); setNextTitle(document.title); }}>Cancel</button>
            </>
          ) : (
            <button className="button-secondary" disabled={busy} onClick={() => setEditing(true)}>Rename</button>
          )}
          <button className="button-secondary" disabled={busy || document.status === "processing"} onClick={onIngest}>Ingest</button>
          {document.status !== "archived" && <button className="button-secondary" disabled={busy} onClick={onArchive}>Archive</button>}
        </div>
      </div>
      <dl className="mt-5 grid gap-3 md:grid-cols-4">
        <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Type</dt><dd className="mt-1 font-bold">{humanize(document.document_type)}</dd></div>
        <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Language</dt><dd className="mt-1 font-bold">{document.language}</dd></div>
        <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Created</dt><dd className="mt-1 font-bold">{formatDate(document.created_at)}</dd></div>
        <div className="rounded-2xl bg-[var(--surface-2)] p-4"><dt className="text-xs font-bold uppercase text-muted">Updated</dt><dd className="mt-1 font-bold">{formatDate(document.updated_at)}</dd></div>
      </dl>
      {document.processing_error && <p className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-800">Needs attention: {document.processing_error}</p>}
    </article>
  );
}
