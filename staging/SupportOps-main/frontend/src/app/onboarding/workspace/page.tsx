"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Circle,
  Loader2,
  PlayCircle,
  Rocket,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { SupGentLogo } from "@/components/brand/supgent-logo";
import { ErrorState, LoadingSkeleton } from "@/components/ui/states";
import { apiRequest } from "@/lib/api/client";
import { tenantContextStore, tokenStore } from "@/lib/api/auth";
import { ApiError, isApiError } from "@/lib/api/errors";
import {
  createWorkspace,
  getWorkspaceOnboarding,
  refreshTenantContext,
  refreshTenantHandoff,
} from "@/lib/api/workspaces";
import { formatDate, humanize } from "@/lib/utils";
import type {
  ActionPolicy,
  CompanyProfileUpdate,
  CompanyProfileUpdateResponse,
  Entitlement,
  HandoffPolicy,
  HandoffPolicyUpdate,
  KnowledgeDocument,
  KnowledgeDocumentCreate,
  KnowledgeIngestionResponse,
  KnowledgeReadiness,
  Simulation,
  SimulationCreate,
  SimulationReadiness,
  Subscription,
  SupportChannel,
  SupportChannelConnectResponse,
  SupportChannelCreate,
  SupportQueue,
  WorkspaceAIConfiguration,
  WorkspaceAISettings,
  WorkspaceAISettingsUpdate,
  WorkspaceLaunchResponse,
  WorkspaceOnboarding,
  WorkspaceOnboardingStep,
} from "@/types/domain";

const workspaceSchema = z.object({
  name: z.string().trim().min(2, "Enter your company or workspace name.").max(255, "Workspace name must be 255 characters or fewer."),
  slug: z.string().trim().toLowerCase().regex(/^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$/, "Use lowercase letters, numbers, and hyphens only.").min(2, "Slug must be at least 2 characters.").max(100, "Slug must be 100 characters or fewer.").optional().or(z.literal("")),
});

const companySchema = z.object({
  website: z.string().trim().url("Enter a valid website, including https://."),
  industry: z.string().trim().min(2, "Enter your industry."),
  company_size: z.string().trim().optional(),
  country: z.string().trim().optional(),
  timezone: z.string().trim().min(1, "Enter a timezone."),
  primary_language: z.string().trim().min(1, "Enter a primary language."),
  monthly_support_volume: z.coerce.number().int().nonnegative().optional().or(z.literal("")),
});

const aiSchema = z.object({
  display_name: z.string().trim().min(2, "Enter an AI display name."),
  default_autonomy_level: z.enum(["suggest_only", "draft", "approval_gated", "autonomous"]),
  tone: z.string().trim().min(1, "Enter a tone."),
  primary_language: z.string().trim().min(1, "Enter a language."),
  response_style: z.string().trim().min(1, "Enter a response style."),
  enabled_for_new_conversations: z.boolean(),
  require_citations_when_available: z.boolean(),
  allow_proactive_messages: z.boolean(),
  max_runtime_seconds: z.coerce.number().int().min(10).max(300),
  max_tool_iterations: z.coerce.number().int().min(1).max(20),
});

const handoffSchema = z.object({
  enabled: z.boolean(),
  default_queue_id: z.string().optional(),
  handoff_on_customer_request: z.boolean(),
  handoff_on_tool_failure: z.boolean(),
  handoff_on_ai_error: z.boolean(),
  handoff_on_approval_required: z.boolean(),
  low_confidence_threshold: z.coerce.number().min(0).max(1),
  notes: z.string().optional(),
});

const knowledgeSchema = z.object({
  title: z.string().trim().min(2, "Add a short title."),
  original_content: z.string().trim().min(20, "Add at least a few sentences of knowledge."),
});

type WorkspaceFormValues = z.infer<typeof workspaceSchema>;
type CompanyFormInput = z.input<typeof companySchema>;
type CompanyFormValues = z.output<typeof companySchema>;
type AIFormInput = z.input<typeof aiSchema>;
type AIFormValues = z.output<typeof aiSchema>;
type HandoffFormInput = z.input<typeof handoffSchema>;
type HandoffFormValues = z.output<typeof handoffSchema>;
type KnowledgeFormValues = z.infer<typeof knowledgeSchema>;

const AUTONOMY_COPY: Record<AIFormValues["default_autonomy_level"], { label: string; detail: string }> = {
  suggest_only: {
    label: "Suggest only",
    detail: "SupGent recommends next steps but does not prepare or execute actions.",
  },
  draft: {
    label: "Draft",
    detail: "SupGent prepares responses and action drafts for your team to review.",
  },
  approval_gated: {
    label: "Approval required",
    detail: "SupGent can prepare actions, then waits for approval before customer-impacting work.",
  },
  autonomous: {
    label: "Autonomous",
    detail: "SupGent can execute allowed actions automatically when policies permit it.",
  },
};

function workspaceErrorMessage(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 0) return "The SupGent API is unavailable. Confirm the backend is running.";
    if (error.status === 401) return "Your session expired. Sign in again to create a workspace.";
    if (error.status === 409) return error.message || "That workspace slug is already in use.";
    if (error.status === 422) return error.message || "Check the workspace details and try again.";
    return error.message;
  }
  return error instanceof Error ? error.message : "Unable to create workspace.";
}

function safeError(error: unknown, fallback: string) {
  if (isApiError(error) && error.status === 422) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

function setupStep(onboarding: WorkspaceOnboarding, key: string) {
  return onboarding.steps.find((step) => step.key === key || step.key.includes(key));
}

function stepStatus(step?: WorkspaceOnboardingStep) {
  if (!step) return "Not started";
  if (step.complete || step.status === "completed") return "Complete";
  if (step.status === "current") return "Next";
  if (step.status === "optional") return "Optional";
  return "Not started";
}

function StatusPill({ children, tone = "neutral" }: { children: ReactNode; tone?: "good" | "warn" | "neutral" }) {
  const classes = {
    good: "border-emerald-200 bg-emerald-50 text-emerald-700",
    warn: "border-amber-200 bg-amber-50 text-amber-800",
    neutral: "border-[var(--border)] bg-[var(--surface-2)] text-muted",
  }[tone];
  return <span className={`rounded-full border px-3 py-1 text-xs font-extrabold uppercase ${classes}`}>{children}</span>;
}

function SetupCard({ title, eyebrow, children, aside }: { title: string; eyebrow: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className="rounded-3xl border border-[var(--border)] bg-surface p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-extrabold uppercase tracking-wide text-muted">{eyebrow}</p>
          <h2 className="mt-1 text-xl font-extrabold text-foreground">{title}</h2>
        </div>
        {aside}
      </div>
      <div className="mt-4">{children}</div>
    </section>
  );
}

function CreateWorkspaceView() {
  const router = useRouter();
  const form = useForm<WorkspaceFormValues>({
    resolver: zodResolver(workspaceSchema),
    defaultValues: { name: "", slug: "" },
  });

  async function submit(values: WorkspaceFormValues) {
    try {
      form.clearErrors("root");
      if (!tokenStore.get()) {
        router.replace("/login?next=%2Fonboarding%2Fworkspace");
        return;
      }

      const created = await createWorkspace({ name: values.name, slug: values.slug || undefined });
      const tenantId = created.tenant.id;
      tenantContextStore.setTenantId(tenantId);
      const handoff = await refreshTenantHandoff();
      const isAvailable = handoff.memberships.some((membership) => membership.tenant_id === tenantId);
      if (!isAvailable) {
        tenantContextStore.clear();
        throw new Error("The new workspace is not available in your active memberships yet.");
      }
      const context = await refreshTenantContext(tenantId);
      if (context.role !== "administrator") {
        tenantContextStore.clear();
        throw new Error("The new workspace did not grant administrator access.");
      }
      router.replace("/onboarding/workspace");
    } catch (error) {
      form.setError("root", { message: workspaceErrorMessage(error) });
    }
  }

  return (
    <main className="min-h-screen bg-background px-6 py-10 text-foreground">
      <div className="mx-auto grid max-w-6xl gap-8 lg:grid-cols-[0.9fr_1.1fr]">
        <section className="rounded-3xl border border-border bg-[#18181B] p-8 text-white shadow-xs dark:bg-[#1E2024]">
          <SupGentLogo className="h-12 w-auto text-white" />
          <p className="eyebrow mt-8 text-[#C4B5FD]">Workspace created first</p>
          <h1 className="mt-3 text-4xl font-extrabold leading-tight tracking-tight">Create your SupGent company workspace.</h1>
          <p className="mt-4 text-sm leading-6 text-white/70">After this, the Setup Center will guide you through channels, knowledge, AI behavior, handoff, testing, and launch.</p>
          <div className="mt-8 grid gap-3 text-sm">
            {["Your global user role stays unchanged.", "A Business trial is prepared by the backend.", "Setup progress persists if you leave and return."].map((item) => (
              <div key={item} className="flex items-center gap-3 rounded-2xl border border-white/10 bg-white/5 p-4">
                <CheckCircle2 aria-hidden className="text-[#C4B5FD]" size={18} />
                <span>{item}</span>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-3xl border border-border bg-surface p-6 shadow-xs sm:p-8">
          <div className="flex items-start gap-4">
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[var(--accent-soft)] text-[var(--accent)]">
              <ShieldCheck aria-hidden size={22} />
            </span>
            <div>
              <p className="eyebrow">Company setup</p>
              <h2 className="mt-1 text-2xl font-extrabold">Start with the basics</h2>
              <p className="mt-2 text-sm text-muted">Use a company-facing name. The workspace slug is optional; SupGent can create a safe unique slug.</p>
            </div>
          </div>

          <form className="mt-8 space-y-5" onSubmit={form.handleSubmit(submit)}>
            <label className="block text-sm font-bold">
              Workspace or company name
              <input className="field mt-2" placeholder="Acme Support" autoComplete="organization" {...form.register("name")} />
            </label>
            {form.formState.errors.name && <p className="-mt-3 text-xs text-[var(--danger)]">{form.formState.errors.name.message}</p>}

            <label className="block text-sm font-bold">
              Slug <span className="font-normal text-muted">(optional)</span>
              <input className="field mt-2" placeholder="acme-support" autoComplete="off" {...form.register("slug")} />
            </label>
            {form.formState.errors.slug && <p className="-mt-3 text-xs text-[var(--danger)]">{form.formState.errors.slug.message}</p>}

            {form.formState.errors.root && <div role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800">{form.formState.errors.root.message}</div>}

            <button className="button-primary w-full" disabled={form.formState.isSubmitting}>
              {form.formState.isSubmitting ? <span className="inline-flex items-center gap-2"><Loader2 aria-hidden className="animate-spin" size={16} />Creating workspace...</span> : "Create workspace"}
            </button>
          </form>

          <p className="mt-5 text-center text-xs text-muted">
            Already belong to a workspace? <Link className="underline" href="/dashboard">Return to dashboard</Link>
          </p>
        </section>
      </div>
    </main>
  );
}

export default function WorkspaceOnboardingPage() {
  const router = useRouter();
  const hasToken = Boolean(tokenStore.get());
  const hasTenant = Boolean(tenantContextStore.getTenantId());

  useEffect(() => {
    if (!hasToken) router.replace("/login?next=%2Fonboarding%2Fworkspace");
  }, [hasToken, router]);

  if (!hasTenant) return <CreateWorkspaceView />;
  return <SetupCenter />;
}

function SetupCenter() {
  const queryClient = useQueryClient();
  const [launchSuccess, setLaunchSuccess] = useState<WorkspaceLaunchResponse | null>(null);
  const [panelError, setPanelError] = useState<string | null>(null);

  const onboarding = useQuery({
    queryKey: ["onboarding"],
    queryFn: getWorkspaceOnboarding,
    staleTime: 15_000,
  });
  const channels = useQuery({
    queryKey: ["channels"],
    queryFn: () => apiRequest<SupportChannel[]>("/channels"),
    staleTime: 20_000,
  });
  const knowledge = useQuery({
    queryKey: ["knowledge-readiness"],
    queryFn: () => apiRequest<KnowledgeReadiness>("/knowledge/readiness"),
    staleTime: 20_000,
  });
  const aiSettings = useQuery({
    queryKey: ["ai-configuration"],
    queryFn: () => apiRequest<WorkspaceAISettings>("/ai/configuration"),
    staleTime: 20_000,
  });
  const workspaceAI = useQuery({
    queryKey: ["workspace-ai-configuration"],
    queryFn: () => apiRequest<WorkspaceAIConfiguration>("/workspace/ai-configuration"),
    staleTime: 20_000,
  });
  const actionPolicies = useQuery({
    queryKey: ["ai-action-policies"],
    queryFn: () => apiRequest<ActionPolicy[]>("/ai/action-policies"),
    staleTime: 30_000,
  });
  const handoff = useQuery({
    queryKey: ["handoff-policy"],
    queryFn: () => apiRequest<HandoffPolicy>("/handoff-policy"),
    staleTime: 20_000,
  });
  const queues = useQuery({
    queryKey: ["queues"],
    queryFn: () => apiRequest<SupportQueue[]>("/assignments/queues"),
    staleTime: 45_000,
  });
  const simulation = useQuery({
    queryKey: ["simulation-readiness"],
    queryFn: () => apiRequest<SimulationReadiness>("/simulations/readiness"),
    staleTime: 20_000,
  });
  const subscription = useQuery({
    queryKey: ["subscription"],
    queryFn: () => apiRequest<Subscription>("/subscription"),
    staleTime: 45_000,
  });
  const entitlements = useQuery({
    queryKey: ["entitlements"],
    queryFn: () => apiRequest<Entitlement>("/entitlements"),
    staleTime: 45_000,
  });

  const refreshSetup = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["onboarding"] }),
      queryClient.invalidateQueries({ queryKey: ["channels"] }),
      queryClient.invalidateQueries({ queryKey: ["knowledge-readiness"] }),
      queryClient.invalidateQueries({ queryKey: ["ai-configuration"] }),
      queryClient.invalidateQueries({ queryKey: ["workspace-ai-configuration"] }),
      queryClient.invalidateQueries({ queryKey: ["handoff-policy"] }),
      queryClient.invalidateQueries({ queryKey: ["simulation-readiness"] }),
      queryClient.invalidateQueries({ queryKey: ["subscription"] }),
      queryClient.invalidateQueries({ queryKey: ["entitlements"] }),
    ]);
  };

  const launch = useMutation({
    mutationFn: () => apiRequest<WorkspaceLaunchResponse>("/onboarding/launch", { method: "POST" }),
    onSuccess: async (response) => {
      setLaunchSuccess(response);
      setPanelError(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["onboarding"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard", "command-center"] }),
      ]);
    },
    onError: async (error) => {
      setPanelError(safeError(error, "SupGent could not launch yet. Refresh setup and review the remaining required step."));
      await queryClient.invalidateQueries({ queryKey: ["onboarding"] });
    },
  });

  const loadingSetup = onboarding.isLoading;
  const setup = onboarding.data;
  const progress = setup ? Math.max(0, Math.min(100, Math.round(setup.readiness_score))) : 0;

  if (loadingSetup) {
    return (
      <main className="min-h-screen bg-background px-6 py-10 text-foreground">
        <div className="mx-auto max-w-6xl">
          <LoadingSkeleton rows={8} />
        </div>
      </main>
    );
  }

  if (onboarding.isError || !setup) {
    return (
      <main className="min-h-screen bg-background px-6 py-10 text-foreground">
        <div className="mx-auto max-w-4xl">
          <ErrorState title="Unable to load setup" detail="SupGent could not load your workspace setup state." retry={() => onboarding.refetch()} />
        </div>
      </main>
    );
  }

  if (launchSuccess) {
    return (
      <main className="min-h-screen bg-background px-6 py-10 text-foreground">
        <div className="mx-auto max-w-3xl rounded-3xl border border-[var(--border)] bg-surface p-8 text-center shadow-sm">
          <SupGentLogo className="mx-auto h-12 w-auto" />
          <StatusPill tone="good">Launched</StatusPill>
          <h1 className="mt-4 text-3xl font-extrabold">SupGent is ready</h1>
          <p className="mt-3 text-sm leading-6 text-muted">Your workspace is now configured to handle support conversations. Backend launch status: {humanize(launchSuccess.status)}.</p>
          <Link className="button-primary mt-6 inline-flex" href={launchSuccess.next_url || "/dashboard/command-center"}>
            Open Command Center
          </Link>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-background px-6 py-8 text-foreground">
      <div className="mx-auto max-w-7xl">
        <header className="rounded-3xl border border-[var(--border)] bg-surface p-6 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-5">
            <div>
              <SupGentLogo className="h-10 w-auto" />
              <p className="mt-6 text-xs font-extrabold uppercase tracking-wide text-[var(--accent)]">Setup Center</p>
              <h1 className="mt-2 text-4xl font-extrabold tracking-tight">Set up SupGent</h1>
              <p className="mt-3 max-w-2xl text-sm leading-6 text-muted">Get {setup.tenant.name} ready to handle customer conversations. You can leave and return without losing progress.</p>
            </div>
            <div className="text-right">
              <StatusPill tone={setup.status === "completed" ? "good" : setup.status === "ready" ? "warn" : "neutral"}>{humanize(setup.status)}</StatusPill>
              <p className="mt-3 text-sm font-bold">{setup.completed_steps} of {setup.total_steps} required steps complete</p>
              {subscription.data && <p className="mt-1 text-xs text-muted">{humanize(subscription.data.plan)} trial{subscription.data.trial_days_remaining != null ? ` · ${subscription.data.trial_days_remaining} days remaining` : ""}</p>}
            </div>
          </div>
          <div className="mt-6">
            <div className="flex items-center justify-between text-sm">
              <span className="font-bold">Progress</span>
              <span className="font-extrabold">{progress}%</span>
            </div>
            <div className="mt-2 h-3 overflow-hidden rounded-full bg-surface-secondary" aria-label={`Setup progress ${progress}%`}>
              <div className="h-full rounded-full bg-[var(--accent)] transition-all" style={{ width: `${progress}%` }} />
            </div>
          </div>
        </header>

        <div className="mt-6 grid gap-6 xl:grid-cols-[22rem_minmax(0,1fr)]">
          <SetupChecklist setup={setup} />

          <div className="space-y-5">
            {panelError && <div role="alert" className="rounded-2xl bg-red-50 p-4 text-sm text-red-800">{panelError}</div>}
            <CompanyStep setup={setup} onSaved={refreshSetup} />
            <ChannelStep channels={channels.data ?? []} isLoading={channels.isLoading} onSaved={refreshSetup} setPanelError={setPanelError} />
            <KnowledgeStep readiness={knowledge.data} isLoading={knowledge.isLoading} onSaved={refreshSetup} setPanelError={setPanelError} />
            <AIStep ai={aiSettings.data} workspaceAI={workspaceAI.data} entitlements={entitlements.data} policies={actionPolicies.data ?? []} isLoading={aiSettings.isLoading || workspaceAI.isLoading} onSaved={refreshSetup} setPanelError={setPanelError} />
            <HandoffStep policy={handoff.data} queues={queues.data ?? []} isLoading={handoff.isLoading || queues.isLoading} onSaved={refreshSetup} setPanelError={setPanelError} />
            <TeamStep />
            <SimulationStep readiness={simulation.data} isLoading={simulation.isLoading} onSaved={refreshSetup} setPanelError={setPanelError} />
            <LaunchStep setup={setup} isLaunching={launch.isPending} onLaunch={() => launch.mutate()} />
          </div>
        </div>
      </div>
    </main>
  );
}

function SetupChecklist({ setup }: { setup: WorkspaceOnboarding }) {
  const orderedKeys = ["company", "channel", "knowledge", "ai_agent", "handoff", "test", "team"];
  const steps = orderedKeys.map((key) => setupStep(setup, key)).filter(Boolean) as WorkspaceOnboardingStep[];
  const remaining = setup.blocking_reasons ?? [];

  return (
    <aside className="rounded-3xl border border-[var(--border)] bg-surface p-5 shadow-sm">
      <h2 className="text-lg font-extrabold">Checklist</h2>
      <p className="mt-1 text-sm text-muted">Backend readiness is the source of truth.</p>
      <div className="mt-5 space-y-3">
        {steps.map((step) => {
          const complete = step.complete || step.status === "completed";
          const current = step.key === setup.current_step || step.status === "current";
          return (
            <a key={step.key} href={`#setup-${step.key}`} className="block rounded-2xl border border-[var(--border)] bg-surface-secondary p-4 hover:bg-surface-hover">
              <div className="flex items-start gap-3">
                {complete ? <CheckCircle2 className="mt-0.5 text-emerald-600" size={18} /> : current ? <PlayCircle className="mt-0.5 text-[var(--accent)]" size={18} /> : <Circle className="mt-0.5 text-muted" size={18} />}
                <div>
                  <p className="font-bold">{step.label}</p>
                  <p className="mt-1 text-xs leading-5 text-muted">{step.description}</p>
                  <p className="mt-2 text-xs font-extrabold uppercase text-muted">{stepStatus(step)}</p>
                </div>
              </div>
            </a>
          );
        })}
      </div>
      <div className="mt-5 rounded-2xl bg-surface-secondary p-4">
        <p className="text-xs font-extrabold uppercase text-muted">Launch</p>
        <p className="mt-1 font-bold">{setup.can_launch ? "Ready when you are" : "Locked by backend readiness"}</p>
        {remaining.length > 0 && <p className="mt-2 text-xs leading-5 text-muted">{remaining.join(" ")}</p>}
      </div>
    </aside>
  );
}

function CompanyStep({ setup, onSaved }: { setup: WorkspaceOnboarding; onSaved: () => Promise<void> }) {
  const [savedCompany, setSavedCompany] = useState<CompanyProfileUpdateResponse["company"] | null>(null);
  const form = useForm<CompanyFormInput, unknown, CompanyFormValues>({
    resolver: zodResolver(companySchema),
    defaultValues: {
      website: "",
      industry: "",
      company_size: "",
      country: "",
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
      primary_language: "English",
      monthly_support_volume: "",
    },
  });
  const mutation = useMutation({
    mutationFn: (values: CompanyFormValues) => {
      const body: CompanyProfileUpdate = {
        website: values.website,
        industry: values.industry,
        timezone: values.timezone,
        primary_language: values.primary_language,
        company_size: values.company_size || null,
        country: values.country || null,
        monthly_support_volume: values.monthly_support_volume === "" ? null : Number(values.monthly_support_volume),
      };
      return apiRequest<CompanyProfileUpdateResponse>("/onboarding/company", { method: "PUT", body });
    },
    onSuccess: async (response) => {
      setSavedCompany(response.company);
      await onSaved();
    },
  });

  const step = setupStep(setup, "company");
  return (
    <div id={`setup-${step?.key ?? "company"}`}>
      <SetupCard title="Company Profile" eyebrow="Step 1" aside={<StatusPill tone={step?.complete ? "good" : "warn"}>{stepStatus(step)}</StatusPill>}>
        <p className="text-sm text-muted">Workspace name: <strong className="text-foreground">{setup.tenant.name}</strong>. Company name editing is not exposed by the current onboarding profile contract.</p>
        {savedCompany?.domain_verification_status && <p className="mt-2 text-sm text-muted">Website status: {humanize(savedCompany.domain_verification_status)}</p>}
        <form className="mt-5 grid gap-4 md:grid-cols-2" onSubmit={form.handleSubmit((values) => mutation.mutate(values))}>
          <label className="text-sm font-bold">Website<input className="field mt-2" placeholder="https://acme.com" {...form.register("website")} /></label>
          <label className="text-sm font-bold">Industry<input className="field mt-2" placeholder="Retail, SaaS, healthcare..." {...form.register("industry")} /></label>
          <label className="text-sm font-bold">Company size<input className="field mt-2" placeholder="11-50" {...form.register("company_size")} /></label>
          <label className="text-sm font-bold">Country<input className="field mt-2" placeholder="United States" {...form.register("country")} /></label>
          <label className="text-sm font-bold">Timezone<input className="field mt-2" placeholder="America/New_York" {...form.register("timezone")} /></label>
          <label className="text-sm font-bold">Primary language<input className="field mt-2" placeholder="English" {...form.register("primary_language")} /></label>
          <label className="text-sm font-bold md:col-span-2">Monthly support volume<input className="field mt-2" placeholder="500" inputMode="numeric" {...form.register("monthly_support_volume")} /></label>
          <FormErrors errors={[form.formState.errors.website?.message, form.formState.errors.industry?.message, form.formState.errors.timezone?.message, form.formState.errors.primary_language?.message, form.formState.errors.monthly_support_volume?.message, mutation.error ? safeError(mutation.error, "Company profile could not be saved.") : null]} />
          <div className="md:col-span-2">
            <button className="button-primary" disabled={mutation.isPending}>{mutation.isPending ? "Saving company..." : "Save and refresh setup"}</button>
          </div>
        </form>
      </SetupCard>
    </div>
  );
}

function ChannelStep({ channels, isLoading, onSaved, setPanelError }: { channels: SupportChannel[]; isLoading: boolean; onSaved: () => Promise<void>; setPanelError: (value: string | null) => void }) {
  const webChat = channels.find((channel) => channel.type === "web_chat");
  const email = channels.find((channel) => channel.type === "email");
  const connectWebChat = useMutation({
    mutationFn: async () => {
      const channel = webChat ?? await apiRequest<SupportChannel>("/channels", {
        method: "POST",
        body: { name: "Web chat", type: "web_chat", is_enabled: true, is_primary: true, configuration: {} } satisfies SupportChannelCreate,
      });
      if (channel.status === "connected") return { channel } satisfies SupportChannelConnectResponse;
      return apiRequest<SupportChannelConnectResponse>(`/channels/${channel.id}/connect`, { method: "POST" });
    },
    onSuccess: async () => {
      setPanelError(null);
      await onSaved();
    },
    onError: (error) => setPanelError(safeError(error, "Web chat could not be connected.")),
  });
  const addEmail = useMutation({
    mutationFn: () => apiRequest<SupportChannel>("/channels", {
      method: "POST",
      body: { name: "Email", type: "email", is_enabled: true, is_primary: false, configuration: {} } satisfies SupportChannelCreate,
    }),
    onSuccess: async () => {
      setPanelError(null);
      await onSaved();
    },
    onError: (error) => setPanelError(safeError(error, "Email channel could not be created.")),
  });

  return (
    <SetupCard title="Connect Support" eyebrow="Step 2" aside={<div className="flex items-center gap-2"><StatusPill tone={channels.some((channel) => channel.status === "connected") ? "good" : "warn"}>{channels.some((channel) => channel.status === "connected") ? "Connected" : "Pending setup"}</StatusPill><Link className="text-xs font-bold text-[var(--accent)] hover:underline" href="/dashboard/channels">Manage</Link></div>}>
      {isLoading ? <LoadingSkeleton rows={3} /> : (
        <div className="grid gap-3 md:grid-cols-2">
          <ChannelCard title="Web chat" detail="Receive customer conversations from your website." channel={webChat} action={<button className="button-primary" disabled={connectWebChat.isPending || webChat?.status === "connected"} onClick={() => connectWebChat.mutate()}>{webChat?.status === "connected" ? "Connected" : connectWebChat.isPending ? "Connecting..." : "Connect web chat"}</button>} />
          <ChannelCard title="Email" detail="Provider connection is required before email can be treated as connected." channel={email} action={<button className="button-secondary" disabled={addEmail.isPending || Boolean(email)} onClick={() => addEmail.mutate()}>{email ? "Provider setup pending" : addEmail.isPending ? "Adding..." : "Add email channel"}</button>} />
        </div>
      )}
    </SetupCard>
  );
}

function ChannelCard({ title, detail, channel, action }: { title: string; detail: string; channel?: SupportChannel; action: ReactNode }) {
  return (
    <article className="rounded-2xl border border-[var(--border)] bg-surface-secondary p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="font-extrabold">{title}</h3>
          <p className="mt-1 text-sm leading-6 text-muted">{detail}</p>
        </div>
        <StatusPill tone={channel?.status === "connected" ? "good" : channel?.status === "error" ? "warn" : "neutral"}>{channel ? humanize(channel.status) : "Not connected"}</StatusPill>
      </div>
      {channel?.entitlement_available === false && <p className="mt-3 text-sm text-amber-700">{channel.entitlement_block_reason ?? "This channel is not available on the current plan."}</p>}
      <div className="mt-4">{action}</div>
    </article>
  );
}

function KnowledgeStep({ readiness, isLoading, onSaved, setPanelError }: { readiness?: KnowledgeReadiness; isLoading: boolean; onSaved: () => Promise<void>; setPanelError: (value: string | null) => void }) {
  const form = useForm<KnowledgeFormValues>({
    resolver: zodResolver(knowledgeSchema),
    defaultValues: { title: "", original_content: "" },
  });
  const mutation = useMutation({
    mutationFn: async (values: KnowledgeFormValues) => {
      const slug = values.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "") || "starter-knowledge";
      const document = await apiRequest<KnowledgeDocument>("/knowledge/documents", {
        method: "POST",
        body: {
          title: values.title,
          slug,
          original_content: values.original_content,
          document_type: "faq",
          language: "en",
          mime_type: "text/plain",
          tags: ["onboarding"],
        } satisfies KnowledgeDocumentCreate,
      });
      return apiRequest<KnowledgeIngestionResponse>(`/knowledge/documents/${document.id}/ingest`, { method: "POST" });
    },
    onSuccess: async () => {
      form.reset();
      setPanelError(null);
      await onSaved();
    },
    onError: (error) => setPanelError(safeError(error, "Knowledge could not be saved.")),
  });

  return (
    <SetupCard title="Add Company Knowledge" eyebrow="Step 3" aside={<div className="flex items-center gap-2"><StatusPill tone={readiness?.ready ? "good" : "warn"}>{readiness?.ready ? "Ready" : "Not ready"}</StatusPill><Link className="text-xs font-bold text-[var(--accent)] hover:underline" href="/dashboard/memory">Manage</Link></div>}>
      {isLoading ? <LoadingSkeleton rows={3} /> : (
        <>
          <p className="text-sm text-muted">Give SupGent information it can use to answer customers. Readiness comes from the backend knowledge check.</p>
          <div className="mt-4 grid gap-3 md:grid-cols-3">
            <MiniMetric label="Usable documents" value={readiness?.usable_documents ?? 0} />
            <MiniMetric label="Active documents" value={readiness?.active_documents ?? 0} />
            <MiniMetric label="Usable content" value={readiness?.usable_chunks ?? 0} />
          </div>
          {!readiness?.ready && <p className="mt-3 text-sm text-muted">{readiness?.reason ?? "Add at least one useful document, then SupGent will refresh readiness."}</p>}
          <form className="mt-5 space-y-4" onSubmit={form.handleSubmit((values) => mutation.mutate(values))}>
            <label className="block text-sm font-bold">Knowledge title<input className="field mt-2" placeholder="Shipping and refund basics" {...form.register("title")} /></label>
            <label className="block text-sm font-bold">Helpful content<textarea className="field mt-2 min-h-32" placeholder="Describe policies, FAQs, or support guidance..." {...form.register("original_content")} /></label>
            <FormErrors errors={[form.formState.errors.title?.message, form.formState.errors.original_content?.message]} />
            <button className="button-primary" disabled={mutation.isPending}>{mutation.isPending ? "Saving knowledge..." : "Add starter knowledge"}</button>
          </form>
        </>
      )}
    </SetupCard>
  );
}

function AIStep({ ai, workspaceAI, entitlements, policies, isLoading, onSaved, setPanelError }: { ai?: WorkspaceAISettings; workspaceAI?: WorkspaceAIConfiguration; entitlements?: Entitlement; policies: ActionPolicy[]; isLoading: boolean; onSaved: () => Promise<void>; setPanelError: (value: string | null) => void }) {
  const form = useForm<AIFormInput, unknown, AIFormValues>({
    resolver: zodResolver(aiSchema),
    values: ai ? {
      display_name: ai.display_name,
      default_autonomy_level: ai.default_autonomy_level,
      tone: ai.tone,
      primary_language: ai.primary_language,
      response_style: ai.response_style,
      enabled_for_new_conversations: ai.enabled_for_new_conversations,
      require_citations_when_available: ai.require_citations_when_available,
      allow_proactive_messages: ai.allow_proactive_messages,
      max_runtime_seconds: ai.max_runtime_seconds,
      max_tool_iterations: ai.max_tool_iterations,
    } : undefined,
    defaultValues: {
      display_name: "SupGent AI",
      default_autonomy_level: "approval_gated",
      tone: "professional",
      primary_language: "English",
      response_style: "concise",
      enabled_for_new_conversations: true,
      require_citations_when_available: true,
      allow_proactive_messages: false,
      max_runtime_seconds: 60,
      max_tool_iterations: 5,
    },
  });
  const mutation = useMutation({
    mutationFn: (values: AIFormValues) => apiRequest<WorkspaceAISettings>("/ai/configuration", {
      method: "PATCH",
      body: values satisfies WorkspaceAISettingsUpdate,
    }),
    onSuccess: async () => {
      setPanelError(null);
      await onSaved();
    },
    onError: (error) => setPanelError(safeError(error, "SupGent AI settings could not be saved.")),
  });
  const selectedAutonomy = useWatch({
    control: form.control,
    name: "default_autonomy_level",
  });

  return (
    <SetupCard title="SupGent AI" eyebrow="Step 4" aside={<div className="flex items-center gap-2"><StatusPill tone={ai?.ready ? "good" : "warn"}>{ai?.ready ? "Configured" : "Needs setup"}</StatusPill><Link className="text-xs font-bold text-[var(--accent)] hover:underline" href="/dashboard/safety">Manage</Link></div>}>
      {isLoading ? <LoadingSkeleton rows={4} /> : (
        <>
          <div className="rounded-2xl bg-surface-secondary p-4">
            <p className="font-bold">{workspaceAI?.ai_enabled === false ? "Paused at workspace level" : ai?.effective_enabled ? "Enabled" : "Not enabled yet"}</p>
            <p className="mt-1 text-sm text-muted">{ai?.reason ?? workspaceAI?.blocking_reason ?? "Configure how SupGent should behave on new conversations."}</p>
            {entitlements && <p className="mt-2 text-xs font-bold uppercase text-muted">{humanize(entitlements.plan)} · {humanize(entitlements.status)}</p>}
          </div>
          <form className="mt-5 grid gap-4 md:grid-cols-2" onSubmit={form.handleSubmit((values) => mutation.mutate(values))}>
            <label className="text-sm font-bold">AI name<input className="field mt-2" {...form.register("display_name")} /></label>
            <label className="text-sm font-bold">Default autonomy<select className="field mt-2" {...form.register("default_autonomy_level")}>{Object.entries(AUTONOMY_COPY).map(([value, copy]) => <option key={value} value={value}>{copy.label}</option>)}</select></label>
            <div className="rounded-2xl bg-surface-secondary p-4 md:col-span-2">
              <p className="font-bold">{AUTONOMY_COPY[selectedAutonomy]?.label}</p>
              <p className="mt-1 text-sm text-muted">{AUTONOMY_COPY[selectedAutonomy]?.detail}</p>
            </div>
            <label className="text-sm font-bold">Tone<input className="field mt-2" {...form.register("tone")} /></label>
            <label className="text-sm font-bold">Language<input className="field mt-2" {...form.register("primary_language")} /></label>
            <label className="text-sm font-bold md:col-span-2">Response style<input className="field mt-2" {...form.register("response_style")} /></label>
            <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" {...form.register("enabled_for_new_conversations")} /> Enable for new conversations</label>
            <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" {...form.register("require_citations_when_available")} /> Use citations when available</label>
            <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" {...form.register("allow_proactive_messages")} /> Allow proactive messages</label>
            <details className="md:col-span-2 rounded-2xl border border-[var(--border)] bg-surface-secondary p-4">
              <summary className="cursor-pointer font-bold">Advanced limits</summary>
              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <label className="text-sm font-bold">Max runtime seconds<input className="field mt-2" inputMode="numeric" {...form.register("max_runtime_seconds")} /></label>
                <label className="text-sm font-bold">Max tool iterations<input className="field mt-2" inputMode="numeric" {...form.register("max_tool_iterations")} /></label>
              </div>
            </details>
            <div className="md:col-span-2 rounded-2xl bg-surface-secondary p-4">
              <p className="font-bold">Action policy summary</p>
              <p className="mt-1 text-sm text-muted">{policies.length} action policy rule(s) loaded. Detailed governance belongs in AI controls, not onboarding.</p>
            </div>
            <button className="button-primary md:col-span-2" disabled={mutation.isPending}>{mutation.isPending ? "Saving AI..." : "Save AI setup"}</button>
          </form>
        </>
      )}
    </SetupCard>
  );
}

function HandoffStep({ policy, queues, isLoading, onSaved, setPanelError }: { policy?: HandoffPolicy; queues: SupportQueue[]; isLoading: boolean; onSaved: () => Promise<void>; setPanelError: (value: string | null) => void }) {
  const form = useForm<HandoffFormInput, unknown, HandoffFormValues>({
    resolver: zodResolver(handoffSchema),
    values: policy ? {
      enabled: policy.enabled,
      default_queue_id: policy.default_queue_id ?? "",
      handoff_on_customer_request: policy.handoff_on_customer_request,
      handoff_on_tool_failure: policy.handoff_on_tool_failure,
      handoff_on_ai_error: policy.handoff_on_ai_error,
      handoff_on_approval_required: policy.handoff_on_approval_required,
      low_confidence_threshold: policy.low_confidence_threshold,
      notes: policy.notes ?? "",
    } : undefined,
    defaultValues: {
      enabled: true,
      default_queue_id: "",
      handoff_on_customer_request: true,
      handoff_on_tool_failure: true,
      handoff_on_ai_error: true,
      handoff_on_approval_required: true,
      low_confidence_threshold: 0.65,
      notes: "",
    },
  });
  const mutation = useMutation({
    mutationFn: (values: HandoffFormValues) => {
      const body: HandoffPolicyUpdate = {
        enabled: values.enabled,
        default_queue_id: values.default_queue_id || null,
        handoff_on_customer_request: values.handoff_on_customer_request,
        handoff_on_tool_failure: values.handoff_on_tool_failure,
        handoff_on_ai_error: values.handoff_on_ai_error,
        handoff_on_approval_required: values.handoff_on_approval_required,
        low_confidence_threshold: Number(values.low_confidence_threshold),
        notes: values.notes || null,
      };
      return apiRequest<HandoffPolicy>("/handoff-policy", { method: "PATCH", body });
    },
    onSuccess: async () => {
      setPanelError(null);
      await onSaved();
    },
    onError: (error) => setPanelError(safeError(error, "Human handoff settings could not be saved.")),
  });

  return (
    <SetupCard title="Human Handoff" eyebrow="Step 5" aside={<div className="flex items-center gap-2"><StatusPill tone={policy?.ready ? "good" : "warn"}>{policy?.ready ? "Configured" : "Needs setup"}</StatusPill><Link className="text-xs font-bold text-[var(--accent)] hover:underline" href="/dashboard/handoff">Manage</Link></div>}>
      {isLoading ? <LoadingSkeleton rows={4} /> : (
        <form className="grid gap-4" onSubmit={form.handleSubmit((values) => mutation.mutate(values))}>
          <p className="text-sm text-muted">Choose when SupGent should involve your team. These are product behaviors, not backend flags.</p>
          <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" {...form.register("enabled")} /> Human handoff enabled</label>
          <label className="text-sm font-bold">Default target queue<select className="field mt-2" {...form.register("default_queue_id")}><option value="">Backend default</option>{queues.map((queue) => <option key={queue.id} value={queue.id}>{queue.name}</option>)}</select></label>
          <div className="grid gap-3 md:grid-cols-2">
            <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" {...form.register("handoff_on_customer_request")} /> Customer asks for a person</label>
            <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" {...form.register("handoff_on_tool_failure")} /> Tool failure</label>
            <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" {...form.register("handoff_on_ai_error")} /> AI error</label>
            <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" {...form.register("handoff_on_approval_required")} /> Approval required</label>
          </div>
          <label className="text-sm font-bold">Low confidence threshold<input className="field mt-2" inputMode="decimal" {...form.register("low_confidence_threshold")} /></label>
          <label className="text-sm font-bold">Notes<textarea className="field mt-2 min-h-24" placeholder="Optional internal note for your team." {...form.register("notes")} /></label>
          {policy?.reason && <p className="text-sm text-muted">{policy.reason}</p>}
          <button className="button-primary" disabled={mutation.isPending}>{mutation.isPending ? "Saving handoff..." : "Save handoff setup"}</button>
        </form>
      )}
    </SetupCard>
  );
}

function TeamStep() {
  return (
    <SetupCard title="Invite Your Team" eyebrow="Optional" aside={<StatusPill>Optional</StatusPill>}>
      <p className="text-sm leading-6 text-muted">Invite support agents and supervisors now or later. This is optional and should not block launch unless the backend says otherwise.</p>
      <div className="mt-4 flex flex-wrap gap-3">
        <Link className="button-primary" href="/dashboard/employees">Invite team</Link>
        <Link className="button-secondary" href="/dashboard">Skip for now</Link>
      </div>
    </SetupCard>
  );
}

function SimulationStep({ readiness, isLoading, onSaved, setPanelError }: { readiness?: SimulationReadiness; isLoading: boolean; onSaved: () => Promise<void>; setPanelError: (value: string | null) => void }) {
  const mutation = useMutation({
    mutationFn: async () => {
      const simulation = await apiRequest<Simulation>("/simulations", {
        method: "POST",
        body: { name: "SupGent setup test", seed: 2026, configuration: { source: "onboarding" } } satisfies SimulationCreate,
      });
      return apiRequest<Simulation>(`/simulations/${simulation.id}/execute`, { method: "POST" });
    },
    onSuccess: async () => {
      setPanelError(null);
      await onSaved();
    },
    onError: (error) => setPanelError(safeError(error, "The setup test could not be started.")),
  });
  const state = readiness?.ready ? "Test passed" : readiness?.completed_runs ? "Test needs attention" : "Not run";

  return (
    <SetupCard title="Test SupGent" eyebrow="Step 6" aside={<StatusPill tone={readiness?.ready ? "good" : "warn"}>{state}</StatusPill>}>
      {isLoading ? <LoadingSkeleton rows={3} /> : (
        <>
          <p className="text-sm leading-6 text-muted">Run a safe sample conversation before going live. The step is complete only after the backend simulation readiness says a run passed.</p>
          <div className="mt-4 grid gap-3 md:grid-cols-3">
            <MiniMetric label="Completed runs" value={readiness?.completed_runs ?? 0} />
            <MiniMetric label="Successful runs" value={readiness?.successful_runs ?? 0} />
            <MiniMetric label="Latest pass" value={readiness?.latest_success_at ? formatDate(readiness.latest_success_at) : "Not recorded"} />
          </div>
          {!readiness?.ready && <p className="mt-3 text-sm text-muted">{readiness?.reason ?? "Run a test and wait for backend-confirmed success."}</p>}
          <button className="button-primary mt-5" disabled={mutation.isPending} onClick={() => mutation.mutate()}>{mutation.isPending ? "Starting test..." : "Run setup test"}</button>
        </>
      )}
    </SetupCard>
  );
}

function LaunchStep({ setup, isLaunching, onLaunch }: { setup: WorkspaceOnboarding; isLaunching: boolean; onLaunch: () => void }) {
  return (
    <SetupCard title="Launch" eyebrow="Final step" aside={<StatusPill tone={setup.can_launch ? "good" : "warn"}>{setup.can_launch ? "Ready" : "Locked"}</StatusPill>}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-sm leading-6 text-muted">Launch is a backend action. SupGent will only go live when `/onboarding/launch` accepts the current setup state.</p>
          {!setup.can_launch && setup.blocking_reasons?.length ? <p className="mt-2 text-sm text-muted">{setup.blocking_reasons.join(" ")}</p> : null}
        </div>
        <button className="button-primary inline-flex items-center gap-2" disabled={!setup.can_launch || isLaunching} onClick={onLaunch} title={setup.can_launch ? "Launch SupGent" : "Complete the backend-required setup steps before launch."}>
          {isLaunching ? <Loader2 className="animate-spin" size={16} /> : <Rocket size={16} />}
          {isLaunching ? "Launching..." : "Launch SupGent"}
        </button>
      </div>
    </SetupCard>
  );
}

function MiniMetric({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="rounded-2xl bg-surface-secondary p-4">
      <p className="text-xs font-extrabold uppercase text-muted">{label}</p>
      <p className="mt-1 font-extrabold">{value}</p>
    </div>
  );
}

function FormErrors({ errors }: { errors: Array<string | null | undefined> }) {
  const visible = errors.filter(Boolean);
  if (visible.length === 0) return null;
  return (
    <div role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800 md:col-span-2">
      {visible[0]}
    </div>
  );
}
