"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowLeft, MailCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { sendStaffPasswordResetEmail } from "@/lib/firebase/session";

const recoverySchema = z.object({
  email: z.string().email("Enter a valid email address"),
});

type RecoveryValues = z.infer<typeof recoverySchema>;

const SUCCESS_MESSAGE =
  "If that email has SupportOps access, recovery instructions will arrive shortly.";

export default function AccountRecoveryPage() {
  const [submittedEmail, setSubmittedEmail] = useState<string | null>(null);
  const form = useForm<RecoveryValues>({
    resolver: zodResolver(recoverySchema),
    defaultValues: { email: "" },
  });

  async function submit(values: RecoveryValues) {
    form.clearErrors("root");
    const email = values.email.trim().toLowerCase();
    try {
      await sendStaffPasswordResetEmail(email);
    } catch {
      form.setError("root", {
        message: "We could not send recovery instructions. Try again shortly.",
      });
      return;
    }
    setSubmittedEmail(email);
  }

  return (
    <main className="grid min-h-screen place-items-center bg-background p-6">
      <section className="w-full max-w-md rounded-3xl border border-border bg-surface p-6 shadow-xs">
        <Link className="inline-flex items-center gap-2 text-sm text-muted underline" href="/login">
          <ArrowLeft size={15} />
          Back to sign in
        </Link>
        <div className="mt-6 flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--accent)]/15 text-[var(--accent)]">
          <MailCheck size={22} />
        </div>
        <p className="eyebrow mt-6">Account recovery</p>
        <h1 className="mt-2 text-3xl font-extrabold tracking-tight">
          Reset your SupportOps password.
        </h1>
        <p className="mt-3 text-sm leading-6 text-muted">
          Enter the email address you use for SupportOps by Supgent. We will send
          recovery instructions if the account is eligible.
        </p>

        {submittedEmail ? (
          <div role="status" className="mt-6 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm leading-6 text-emerald-900 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-100">
            <strong className="block font-semibold">Check your inbox</strong>
            <span>{SUCCESS_MESSAGE}</span>
          </div>
        ) : (
          <form className="mt-6 space-y-5" noValidate onSubmit={form.handleSubmit(submit)}>
            <label className="block text-sm font-bold">
              Email address
              <input
                className="field mt-2"
                type="email"
                autoComplete="email"
                {...form.register("email")}
              />
            </label>
            {form.formState.errors.email && (
              <p className="-mt-3 text-xs text-[var(--danger)]">
                {form.formState.errors.email.message}
              </p>
            )}
            {form.formState.errors.root && (
              <div role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200">
                {form.formState.errors.root.message}
              </div>
            )}
            <button className="button-primary w-full" disabled={form.formState.isSubmitting}>
              {form.formState.isSubmitting ? "Sending…" : "Send recovery instructions"}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
