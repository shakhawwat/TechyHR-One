"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/providers/auth-provider";
import { CaseCreateForm } from "@/features/evaluations/case-create-form";
import { JsonViewer } from "@/components/ui/json-viewer";
import { MetricCard, MetricGrid } from "@/components/ui/metric-card";
import { PageHeader } from "@/components/ui/page-header";
import { ContractGap, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { formatDate } from "@/lib/utils";
import type { EvaluationDataset, EvaluationExecution } from "@/types/domain";

export default function DatasetDetailPage() {
  const { user, role } = useAuth();
  const { datasetId } = useParams<{ datasetId: string }>();
  const [confirm, setConfirm] = useState<"activate" | "execute" | null>(null);
  const router = useRouter();
  const client = useQueryClient();
  const isAdministrator = (role ?? user?.role) === "administrator";
  const query = useQuery({ queryKey: ["evaluation-dataset", datasetId], queryFn: () => apiRequest<EvaluationDataset>(`/evaluations/datasets/${datasetId}`), enabled: isAdministrator });
  const activate = useMutation({ mutationFn: () => apiRequest<EvaluationDataset>(`/evaluations/datasets/${datasetId}/activate`, { method: "POST" }), onSuccess: () => { client.invalidateQueries({ queryKey: ["evaluation-dataset", datasetId] }); setConfirm(null); } });
  const execute = useMutation({ mutationFn: () => apiRequest<EvaluationExecution>(`/evaluations/datasets/${datasetId}/execute`, { method: "POST" }), onSuccess: (result) => router.push(`/dashboard/evaluations/executions/${result.id}`) });
  if (!isAdministrator) return <ErrorState title="Forbidden" detail="Evaluation dataset details require an Administrator role." />;
  if (query.isLoading) return <LoadingSkeleton />;
  if (query.isError) return <ErrorState title="Dataset unavailable" detail={query.error.message} retry={() => query.refetch()} />;
  const data = query.data!;
  return <><PageHeader eyebrow="Evaluation dataset" title={data.name} description={data.description ?? "No dataset description"} actions={<div className="flex gap-2"><StatusBadge value={data.status} />{data.status === "draft" && <button className="button-secondary" onClick={() => setConfirm("activate")}>Activate</button>}{data.status === "active" && <button className="button-primary" onClick={() => setConfirm("execute")}>Execute dataset</button>}</div>} />
    <MetricGrid><MetricCard label="Version" value={data.version} /><MetricCard label="Cases" value={data.case_count} /><MetricCard label="Status" value={<StatusBadge value={data.status} />} /><MetricCard label="Created" value={<span className="text-base">{formatDate(data.created_at)}</span>} /></MetricGrid>
    <div className="mt-5"><JsonViewer value={data.metadata_json} label="Dataset metadata" /></div>
    {confirm && <div role="alertdialog" aria-modal="true" className="panel mt-5 border-amber-300 p-5"><h2 className="font-extrabold">Confirm {confirm}</h2><p className="mt-2 text-sm text-muted">{confirm === "activate" ? "Activation makes the dataset immutable and enables execution." : "Execution creates deterministic result records. It does not mutate tickets, orders, payments, or fulfillment."}</p><div className="mt-4 flex gap-2"><button className="button-primary" onClick={() => confirm === "activate" ? activate.mutate() : execute.mutate()}>{confirm === "activate" ? "Confirm activation" : "Confirm execution"}</button><button className="button-secondary" onClick={() => setConfirm(null)}>Cancel</button></div></div>}
    <div className="mt-6">{data.status === "draft" ? <CaseCreateForm datasetId={datasetId} /> : <div className="panel p-5"><h2 className="font-bold">Dataset is immutable</h2><p className="mt-2 text-sm text-muted">Active datasets cannot accept new cases.</p></div>}</div>
    <div className="mt-5"><ContractGap>The dataset detail response includes case_count but not the case collection, and there is no dataset-case list endpoint. Existing cases cannot be rendered without inventing an API.</ContractGap></div>
  </>;
}
