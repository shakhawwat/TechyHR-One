"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useAuth } from "@/providers/auth-provider";
import { DatasetCreateForm } from "@/features/evaluations/dataset-create-form";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { apiRequest } from "@/lib/api/client";
import { formatDate } from "@/lib/utils";
import type { EvaluationDataset } from "@/types/domain";
import { normalizeEvaluationDatasets } from "@/features/evaluations/list-normalizers";

export default function DatasetsPage() {
  const { user, role } = useAuth();
  const isAdministrator = (role ?? user?.role) === "administrator";
  const query = useQuery({
    queryKey: ["evaluation-datasets"],
    queryFn: async () =>
      normalizeEvaluationDatasets(
        await apiRequest<EvaluationDataset[] | { items?: EvaluationDataset[]; datasets?: EvaluationDataset[] }>(
          "/evaluations/datasets",
        ),
      ),
    enabled: isAdministrator,
  });
  const datasets = query.data ?? [];

  return <>
    <PageHeader eyebrow="AI Quality" title="AI Quality" description="Versioned, deterministic regression cases for agent routing, policy, and safety behavior." onRefresh={() => query.refetch()} />
    {!isAdministrator ? (
      <ErrorState
        title="Forbidden"
        detail="Evaluation datasets require an Administrator role."
      />
    ) : (
      <DatasetCreateForm />
    )}
    <div className="mt-5">
      {!isAdministrator ? null : query.isLoading ? <LoadingSkeleton /> : query.isError ? <ErrorState retry={() => query.refetch()} detail="The dataset list endpoint returned data that could not be rendered safely." /> : datasets.length === 0 ? <EmptyState title="No evaluation datasets found" detail="Create a dataset to begin regression testing." /> : <div className="panel overflow-x-auto"><table><thead><tr><th>Name</th><th>Version</th><th>Status</th><th>Cases</th><th>Created</th></tr></thead><tbody>{datasets.map((dataset) => <tr key={dataset.id}><td><Link className="font-bold hover:text-[var(--accent)]" href={`/dashboard/evaluations/datasets/${dataset.id}`}>{dataset.name}</Link><p className="mt-1 max-w-lg text-xs text-muted">{dataset.description ?? "No description provided."}</p></td><td className="font-mono text-sm">{dataset.version}</td><td><StatusBadge value={dataset.status} /></td><td>{dataset.case_count}</td><td className="text-sm text-muted">{formatDate(dataset.created_at)}</td></tr>)}</tbody></table></div>}
    </div>
  </>;
}
