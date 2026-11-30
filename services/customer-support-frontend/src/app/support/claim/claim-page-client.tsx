"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { exchangeCustomerPortalClaim } from "@/lib/api/client";
import { customerTokenStore } from "@/lib/api/auth";
import { isApiError } from "@/lib/api/errors";

function safeMessage(error: unknown) {
  if (!isApiError(error)) {
    return "We could not verify this secure link right now. Please try again.";
  }
  if (error.status === 409) {
    return "This secure link has already been used. Open the latest link from your request confirmation or submit a new support request.";
  }
  if (error.status === 410) {
    return "This secure link has expired. Submit a new support request if you need a fresh access link.";
  }
  return "This secure link is invalid or no longer available.";
}

export function ClaimPageClient({ token }: { token: string | null }) {
  const router = useRouter();
  const startedRef = useRef(false);
  const [error, setError] = useState<unknown>(null);
  const [isPending, setIsPending] = useState(Boolean(token));

  useEffect(() => {
    if (!token) {
      return;
    }
    if (startedRef.current) {
      return;
    }
    startedRef.current = true;

    setIsPending(true);
    setError(null);

    void exchangeCustomerPortalClaim(token)
      .then((payload) => {
        customerTokenStore.set(payload.access_token);
        setIsPending(false);
        router.replace(payload.redirect_url);
      })
      .catch((claimError: unknown) => {
        setError(claimError);
        setIsPending(false);
      });
  }, [router, token]);

  return (
    <main className="min-h-screen bg-[var(--background)] px-4 py-12 sm:px-6 lg:px-8">
      <div className="panel mx-auto max-w-2xl p-8">
        <p className="eyebrow">Secure ticket access</p>
        <h1 className="mt-3 text-4xl font-extrabold tracking-tight text-[var(--foreground)]">
          Opening your support conversation
        </h1>
        <p className="mt-4 text-base leading-8 text-muted">
          We&apos;re verifying your secure continuation link and preparing your ticket view.
        </p>

        {!token ? (
          <div className="mt-8 rounded-2xl border border-[color-mix(in_srgb,var(--danger)_25%,white)] bg-[color-mix(in_srgb,var(--danger)_6%,white)] p-5 text-sm text-[var(--danger)]">
            No secure claim token was provided. Return to the support request confirmation and open the secure link again.
          </div>
        ) : error ? (
          <div className="mt-8 rounded-2xl border border-[color-mix(in_srgb,var(--danger)_25%,white)] bg-[color-mix(in_srgb,var(--danger)_6%,white)] p-5 text-sm text-[var(--danger)]">
            {safeMessage(error)}
          </div>
        ) : (
          <div className="mt-8 flex items-center gap-3 rounded-2xl border border-[color-mix(in_srgb,var(--accent)_22%,white)] bg-[var(--surface-2)] p-5 text-sm">
            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-[var(--accent)]" />
            {isPending ? "Verifying secure access…" : "Redirecting to your ticket…"}
          </div>
        )}
      </div>
    </main>
  );
}
