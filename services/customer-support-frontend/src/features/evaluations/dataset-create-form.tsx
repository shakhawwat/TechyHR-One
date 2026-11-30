"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { apiRequest } from "@/lib/api/client";
import type { EvaluationDataset, EvaluationDatasetCreate } from "@/types/domain";
import { useToast } from "@/components/ui/toast";

const schema = z.object({
  name: z.string().min(2).max(200),
  description: z.string().optional(),
  version: z.string().min(1).max(50),
});
type Values = z.infer<typeof schema>;

export function DatasetCreateForm() {
  const queryClient = useQueryClient();
  const notify = useToast();
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { name: "", description: "", version: "1.0.0" } });
  const mutation = useMutation({
    mutationFn: (values: Values) => apiRequest<EvaluationDataset>("/evaluations/datasets", { method: "POST", body: { ...values, description: values.description || null, metadata_json: {} } satisfies EvaluationDatasetCreate }),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["evaluation-datasets"] }); form.reset(); notify({ title: "Dataset created" }); },
  });
  return (
    <details className="panel p-5">
      <summary className="cursor-pointer font-bold">Create evaluation dataset</summary>
      <form className="mt-5 grid gap-4 md:grid-cols-2" onSubmit={form.handleSubmit((values) => mutation.mutate(values))}>
        <label className="text-sm font-bold">Name<input className="field mt-2" {...form.register("name")} /></label>
        <label className="text-sm font-bold">Version<input className="field mt-2 font-mono" {...form.register("version")} /></label>
        <label className="text-sm font-bold md:col-span-2">Description<textarea className="field mt-2 min-h-24" {...form.register("description")} /></label>
        {Object.values(form.formState.errors)[0] && <p className="text-sm text-[var(--danger)] md:col-span-2">Check the dataset name and version.</p>}
        {mutation.isError && <p className="text-sm text-[var(--danger)] md:col-span-2">{mutation.error.message}</p>}
        <button className="button-primary md:col-span-2 md:w-fit" disabled={mutation.isPending}>{mutation.isPending ? "Creating…" : "Create draft dataset"}</button>
      </form>
    </details>
  );
}
