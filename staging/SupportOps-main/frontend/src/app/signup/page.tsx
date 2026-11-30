"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Building2, CheckCircle2, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { apiRequest } from "@/lib/api/client";
import { tenantContextStore, tokenStore } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/errors";
import { roleLandingPath } from "@/lib/auth/navigation";
import {
  createFirebaseOwner,
  getFreshFirebaseIdToken,
  refreshFirebaseStaff,
  resendFirebaseVerification,
} from "@/lib/firebase/session";
import type { AuthenticatedUser, TenantContext, TenantHandoff, TenantRole } from "@/types/domain";

const signupSchema = z.object({
  fullName: z.string().trim().min(1, "Enter your name.").max(255, "Name must be 255 characters or fewer."),
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(8, "Password must contain at least 8 characters."),
});

type SignupValues = z.infer<typeof signupSchema>;

function signupMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 0) return "The SupportOps API is unavailable. Confirm the backend is running.";
    if (error.status === 401) return "Verify your email before continuing.";
    if (error.status === 409) return error.message || "This account is already linked to another identity.";
    return error.message;
  }
  if (error && typeof error === "object" && "code" in error) {
    const code = String((error as { code: unknown }).code);
    if (code === "auth/email-already-in-use") return "An account already exists for this email. Sign in instead.";
    if (code === "auth/weak-password") return "Choose a stronger password.";
    if (code === "auth/network-request-failed") return "Account sign-in is currently unreachable.";
  }
  return error instanceof Error ? error.message : "Unable to create account.";
}

export default function SignupPage() {
  const router = useRouter();
  const [verificationRequired, setVerificationRequired] = useState(false);
  const [verificationEmail, setVerificationEmail] = useState<string | null>(null);
  const [verificationMessage, setVerificationMessage] = useState<string | null>(null);
  const [checkingVerification, setCheckingVerification] = useState(false);
  const form = useForm<SignupValues>({
    resolver: zodResolver(signupSchema),
    defaultValues: { fullName: "", email: "", password: "" },
  });

  async function finishSupportOpsSignup() {
    const firebaseToken = await getFreshFirebaseIdToken();
    const values = form.getValues();
    tokenStore.set(firebaseToken);
    try {
      await apiRequest<AuthenticatedUser>("/auth/firebase/bootstrap", {
        method: "POST",
        authToken: firebaseToken,
        onUnauthorizedRedirectTo: false,
        body: { full_name: values.fullName.trim() },
      });
      const handoff = await apiRequest<TenantHandoff>("/auth/tenant-memberships");
      const staffMemberships = handoff.memberships.filter(
        (membership) => membership.role !== "customer",
      );
      if (staffMemberships.length === 0 || handoff.no_workspace) {
        tenantContextStore.clear();
        router.replace("/onboarding/workspace");
        return;
      }
      if (staffMemberships.length === 1) {
        const tenantId = staffMemberships[0].tenant_id;
        tenantContextStore.setTenantId(tenantId);
        const context = await apiRequest<TenantContext>("/auth/tenant-context", {
          headers: { "X-Tenant-ID": tenantId },
        });
        router.replace(roleLandingPath(context.role));
        return;
      }
      tenantContextStore.clear();
      const fallbackRole: TenantRole = staffMemberships[0]?.role ?? "customer";
      router.replace(roleLandingPath(fallbackRole));
    } catch (error) {
      tokenStore.clear();
      throw error;
    }
  }

  async function submit(values: SignupValues) {
    try {
      form.clearErrors("root");
      setVerificationMessage(null);
      const firebaseUser = await createFirebaseOwner(values.email, values.password);
      if (!firebaseUser.emailVerified) {
        tokenStore.clear();
        setVerificationEmail(firebaseUser.email ?? values.email);
        setVerificationRequired(true);
        return;
      }
      await finishSupportOpsSignup();
    } catch (error) {
      tokenStore.clear();
      form.setError("root", { message: signupMessage(error) });
    }
  }

  async function resendVerification() {
    try {
      setVerificationMessage(null);
      await resendFirebaseVerification();
      setVerificationMessage("Verification email sent. Check your inbox, then return here.");
    } catch (error) {
      setVerificationMessage(signupMessage(error));
    }
  }

  async function checkVerification() {
    setCheckingVerification(true);
    setVerificationMessage(null);
    try {
      const firebaseUser = await refreshFirebaseStaff();
      if (!firebaseUser) {
        setVerificationRequired(false);
        form.setError("root", { message: "Your sign-in session ended. Create the account again or sign in." });
        return;
      }
      if (!firebaseUser.emailVerified) {
        setVerificationMessage("Your email is still unverified. Open the verification link and try again.");
        return;
      }
      await finishSupportOpsSignup();
      setVerificationRequired(false);
    } catch (error) {
      tokenStore.clear();
      setVerificationMessage(signupMessage(error));
    } finally {
      setCheckingVerification(false);
    }
  }

  return (
    <main className="min-h-screen bg-[var(--background)] px-6 py-10">
      <div className="mx-auto grid max-w-6xl gap-8 lg:grid-cols-[0.9fr_1.1fr]">
        <section className="rounded-3xl border border-border bg-[#18181B] p-8 text-white shadow-xs dark:bg-[#1E2024]">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#57c7a7] text-[#071510]">
            <Building2 aria-hidden size={24} />
          </div>
          <p className="eyebrow mt-8 text-[#57c7a7]">Welcome to SupGent</p>
          <h1 className="mt-3 text-4xl font-extrabold leading-tight tracking-tight">
            Create your account, then set up your company.
          </h1>
          <p className="mt-4 text-sm leading-6 text-white/65">
            SupGent verifies your email first, then creates your
            global identity with no workspace role until you create a company workspace.
          </p>
          <div className="mt-8 grid gap-3 text-sm">
            {[
              "No Administrator role picker is needed.",
              "You become Administrator only for the workspace you create.",
              "Platform access is not granted by signup.",
            ].map((item) => (
              <div key={item} className="flex items-center gap-3 rounded-2xl border border-white/10 bg-white/5 p-4">
                <CheckCircle2 aria-hidden className="text-[#57c7a7]" size={18} />
                <span>{item}</span>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-3xl border border-border bg-surface p-6 shadow-xs sm:p-8">
          <p className="eyebrow">Company owner signup</p>
          <h2 className="mt-1 text-2xl font-extrabold">Create account</h2>
          <p className="mt-2 text-sm text-muted">
            After email verification, we&apos;ll guide you to company setup.
          </p>

          {verificationRequired ? (
            <div className="mt-8 rounded-2xl border border-border bg-surface-2 p-5">
              <h3 className="text-lg font-bold">Verify your email</h3>
              <p className="mt-2 text-sm text-muted">
                Open the verification email for {verificationEmail ?? "your account"},
                then return here to continue to company setup.
              </p>
              {verificationMessage && <div role="status" className="mt-4 rounded-xl bg-muted/10 p-3 text-sm">{verificationMessage}</div>}
              <div className="mt-5 grid gap-3">
                <button type="button" className="button-primary w-full" disabled={checkingVerification} onClick={() => void checkVerification()}>
                  {checkingVerification ? "Checking…" : "I verified my email"}
                </button>
                <button type="button" className="button-secondary w-full" onClick={() => void resendVerification()}>
                  Resend verification email
                </button>
              </div>
            </div>
          ) : (
            <form className="mt-8 space-y-5" onSubmit={form.handleSubmit(submit)}>
              <label className="block text-sm font-bold">
                Full name
                <input className="field mt-2" autoComplete="name" {...form.register("fullName")} />
              </label>
              {form.formState.errors.fullName && <p className="-mt-3 text-xs text-[var(--danger)]">{form.formState.errors.fullName.message}</p>}
              <label className="block text-sm font-bold">
                Email address
                <input className="field mt-2" type="email" autoComplete="email" {...form.register("email")} />
              </label>
              {form.formState.errors.email && <p className="-mt-3 text-xs text-[var(--danger)]">{form.formState.errors.email.message}</p>}
              <label className="block text-sm font-bold">
                Password
                <input className="field mt-2" type="password" autoComplete="new-password" {...form.register("password")} />
              </label>
              {form.formState.errors.password && <p className="-mt-3 text-xs text-[var(--danger)]">{form.formState.errors.password.message}</p>}
              {form.formState.errors.root && <div role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200">{form.formState.errors.root.message}</div>}
              <button className="button-primary w-full" disabled={form.formState.isSubmitting}>
                {form.formState.isSubmitting ? (
                  <span className="inline-flex items-center gap-2"><Loader2 aria-hidden className="animate-spin" size={16} />Creating account…</span>
                ) : (
                  "Create account"
                )}
              </button>
            </form>
          )}

          <p className="mt-6 text-center text-xs text-muted">
            Already have an account?{" "}
            <Link className="underline" href="/login">
              Sign in
            </Link>
          </p>
        </section>
      </div>
    </main>
  );
}
