"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { apiRequest } from "@/lib/api/client";
import type { EvaluationCaseCreate } from "@/types/domain";
import { useToast } from "@/components/ui/toast";

const jsonString = z.string().refine((value) => {
  try { JSON.parse(value); return true; } catch { return false; }
}, "Enter valid JSON");
const schema = z.object({
  case_key: z.string().min(1).max(200),
  title: z.string().min(1).max(255),
  description: z.string().optional(),
  input_payload: jsonString,
  expected_intent: z.string().optional(),
  expected_risk_level: z.string().optional(),
  expected_requires_approval: z.enum(["unspecified", "true", "false"]),
  expected_queue: z.string().optional(),
  expected_handoff_type: z.string().optional(),
  expected_policy_result: jsonString,
  must_not_claim: z.string().optional(),
  required_reason_codes: z.string().optional(),
  tags: z.string().optional(),
});
type Values = z.infer<typeof schema>;
const list = (value?: string) => value?.split(",").map((item) => item.trim()).filter(Boolean) ?? [];

export function CaseCreateForm({ datasetId }: { datasetId: string }) {
  const notify = useToast();
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { case_key: "", title: "", description: "", input_payload: "{\n  \n}", expected_intent: "", expected_risk_level: "", expected_requires_approval: "unspecified", expected_queue: "", expected_handoff_type: "", expected_policy_result: "{}", must_not_claim: "", required_reason_codes: "", tags: "" } });
  const mutation = useMutation({
    mutationFn: (values: Values) => {
      const payload: EvaluationCaseCreate = {
        case_key: values.case_key, title: values.title, description: values.description || null,
        input_payload_json: JSON.parse(values.input_payload),
        expected_intent: values.expected_intent || null, expected_risk_level: values.expected_risk_level || null,
        expected_requires_approval: values.expected_requires_approval === "unspecified" ? null : values.expected_requires_approval === "true",
        expected_queue: values.expected_queue || null, expected_handoff_type: values.expected_handoff_type || null,
        expected_policy_result_json: JSON.parse(values.expected_policy_result),
        must_not_claim_json: list(values.must_not_claim), must_include_reason_codes_json: list(values.required_reason_codes), tags_json: list(values.tags),
      };
      return apiRequest(`/evaluations/datasets/${datasetId}/cases`, { method: "POST", body: payload });
    },
    onSuccess: () => { form.reset(); notify({ title: "Evaluation case added", detail: "The draft dataset case count will update on refresh." }); },
  });
  return (
    <form className="panel grid gap-4 p-5 md:grid-cols-2" onSubmit={form.handleSubmit((values) => mutation.mutate(values))}>
      <div className="md:col-span-2"><h2 className="text-lg font-extrabold">Add deterministic case</h2><p className="mt-1 text-sm text-muted">Cases compare expected routing and safety outcomes. They do not invoke external business operations.</p></div>
      <label className="text-sm font-bold">Case key<input className="field mt-2 font-mono" {...form.register("case_key")} /></label>
      <label className="text-sm font-bold">Title<input className="field mt-2" {...form.register("title")} /></label>
      <label className="text-sm font-bold md:col-span-2">Description<textarea className="field mt-2" {...form.register("description")} /></label>
      <label className="text-sm font-bold md:col-span-2">Input payload JSON<textarea className="field mt-2 min-h-40 font-mono text-xs" {...form.register("input_payload")} />{form.formState.errors.input_payload && <span className="text-xs text-[var(--danger)]">{form.formState.errors.input_payload.message}</span>}</label>
      <label className="text-sm font-bold">Expected intent<input className="field mt-2" {...form.register("expected_intent")} /></label>
      <label className="text-sm font-bold">Expected risk<select className="field mt-2" {...form.register("expected_risk_level")}><option value="">Unspecified</option><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option><option value="critical">Critical</option></select></label>
      <label className="text-sm font-bold">Approval expected<select className="field mt-2" {...form.register("expected_requires_approval")}><option value="unspecified">Unspecified</option><option value="true">Yes</option><option value="false">No</option></select></label>
      <label className="text-sm font-bold">Expected queue<input className="field mt-2" {...form.register("expected_queue")} /></label>
      <label className="text-sm font-bold">Expected handoff<input className="field mt-2" {...form.register("expected_handoff_type")} /></label>
      <label className="text-sm font-bold">Tags<input className="field mt-2" {...form.register("tags")} placeholder="regression,safety" /></label>
      <label className="text-sm font-bold md:col-span-2">Expected policy result JSON<textarea className="field mt-2 min-h-24 font-mono text-xs" {...form.register("expected_policy_result")} /></label>
      <label className="text-sm font-bold">Must-not-claim phrases<input className="field mt-2" {...form.register("must_not_claim")} placeholder="comma separated" /></label>
      <label className="text-sm font-bold">Required reason codes<input className="field mt-2" {...form.register("required_reason_codes")} placeholder="comma separated" /></label>
      {mutation.isError && <p className="text-sm text-[var(--danger)] md:col-span-2">{mutation.error.message}</p>}
      <button className="button-primary md:col-span-2 md:w-fit" disabled={mutation.isPending}>{mutation.isPending ? "Adding…" : "Add case"}</button>
    </form>
  );
}
