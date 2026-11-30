"use client";

import { CheckCircle2, LockKeyhole, MailCheck, UserPlus } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useEffect, useRef, useState } from "react";

import { roleLandingPath } from "@/lib/auth/navigation";
import { apiRequest } from "@/lib/api/client";
import { tenantContextStore, tokenStore } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/errors";
import { exchangeStaffInvitation, previewStaffInvitation } from "@/lib/api/staff-invitations";
import {
  createFirebaseInvitee,
  getFreshFirebaseIdToken,
  refreshFirebaseInvitee,
  resendFirebaseVerification,
  signInFirebaseInvitee,
  signOutFirebaseIfConfigured,
  type FirebaseUserSnapshot,
} from "@/lib/firebase/session";
import type { AuthenticatedUser, StaffInvitationPreview, TenantContext, TenantHandoff } from "@/types/domain";

type Mode = "signin" | "create";
type FlowState = "auth" | "verification" | "exchanging" | "success";

function firebaseMessage(error: unknown): string {
  if (error && typeof error === "object" && "code" in error) {
    const code = String((error as { code: unknown }).code);
    if (code === "auth/email-already-in-use") {
      return "An account already exists for this email. Sign in instead.";
    }
    if (
      code === "auth/invalid-credential"
      || code === "auth/user-not-found"
      || code === "auth/wrong-password"
    ) {
      return "The email or password is incorrect.";
    }
    if (code === "auth/weak-password") {
      return "Choose a stronger password before continuing.";
    }
    if (code === "auth/too-many-requests") {
      return "Too many authentication attempts. Try again later.";
    }
    if (code === "auth/network-request-failed") {
      return "Account sign-in is currently unreachable.";
    }
  }
  return error instanceof Error ? error.message : "Account sign-in failed.";
}

function invitationMessage(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return "We could not accept this invitation. Try again.";
  }
  if (error.status === 0) {
    return "The SupportOps API is unavailable. Check your connection and try again.";
  }

  const message = error.message.toLowerCase();
  if (error.status === 404 || message.includes("not found")) {
    return "This invitation is invalid or no longer available.";
  }
  if (message.includes("expired")) {
    return "This invitation has expired. Ask an administrator for a new invitation.";
  }
  if (message.includes("no longer usable") || message.includes("pending invitations")) {
    return "This invitation has already been used, revoked, or is no longer available.";
  }
  if (message.includes("does not match the invited email")) {
    return "This invitation was issued to a different email address. Sign in with the invited email to continue.";
  }
  if (message.includes("already linked to another")) {
    return "This account is already linked to a different SupportOps identity.";
  }
  if (message.includes("inactive")) {
    return "This SupportOps account or workspace is inactive. Contact an administrator.";
  }
  if (error.status === 401) {
    return "Your sign-in session could not be verified. Sign in again and retry.";
  }
  return "This invitation could not be accepted. Contact an administrator if the problem continues.";
}

export default function StaffInvitationAcceptancePage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const invitationToken = searchParams.get("token")?.trim() ?? "";

  const [mode, setMode] = useState<Mode>("signin");
  const [flowState, setFlowState] = useState<FlowState>("auth");
  const [firebaseUser, setFirebaseUser] = useState<FirebaseUserSnapshot | null>(null);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [verificationNote, setVerificationNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<StaffInvitationPreview | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [wrongAccount, setWrongAccount] = useState<{ invited: string; current: string } | null>(null);
  const [successLandingPath, setSuccessLandingPath] = useState(roleLandingPath("support_agent"));
  const successRedirectTimeout = useRef<number | null>(null);

  function clearSuccessRedirect() {
    if (successRedirectTimeout.current !== null) {
      window.clearTimeout(successRedirectTimeout.current);
      successRedirectTimeout.current = null;
    }
  }

  function navigateToWorkspace(path: string) {
    clearSuccessRedirect();
    router.replace(path);
  }

  useEffect(() => {
    return clearSuccessRedirect;
  }, []);

  useEffect(() => {
    let cancelled = false;
    void refreshFirebaseInvitee()
      .then((current) => {
        if (!cancelled && current) setFirebaseUser(current);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!invitationToken) return;
    let cancelled = false;
    void previewStaffInvitation(invitationToken)
      .then((result) => {
        if (!cancelled) {
          setPreview(result);
        }
      })
      .catch((cause) => {
        if (!cancelled) setPreviewError(invitationMessage(cause));
      });
    return () => {
      cancelled = true;
    };
  }, [invitationToken]);

  function hasWrongEmail(userEmail: string | null | undefined) {
    return Boolean(
      preview?.invited_email
      && userEmail
      && preview.invited_email.toLowerCase() !== userEmail.toLowerCase(),
    );
  }

  function showWrongAccount(userEmail: string | null | undefined) {
    if (!hasWrongEmail(userEmail) || !preview?.invited_email || !userEmail) return false;
    setWrongAccount({ invited: preview.invited_email, current: userEmail });
    setError(null);
    setFlowState("auth");
    return true;
  }

  async function finishExchange(name?: string, verifiedEmail = firebaseUser?.emailVerified === true) {
    if (!invitationToken) {
      setError("The invitation link is missing its secure token.");
      return;
    }

    setFlowState("exchanging");
    setBusy(true);
    setError(null);
    setWrongAccount(null);
    try {
      if (showWrongAccount(firebaseUser?.email)) {
        return;
      }
      const exchangeToken = await getFreshFirebaseIdToken();
      const exchange = await exchangeStaffInvitation(exchangeToken, {
        invitation_token: invitationToken,
        full_name: name?.trim() || undefined,
      });

      const freshToken = await getFreshFirebaseIdToken();
      queryClient.clear();
      tokenStore.set(freshToken);

      await apiRequest<AuthenticatedUser>("/auth/me", {
        onUnauthorizedRedirectTo: false,
      });

      const handoff = await apiRequest<TenantHandoff>("/auth/tenant-memberships", {
        onUnauthorizedRedirectTo: false,
      });
      const invitedMembership = handoff.memberships.find(
        (membership) => membership.tenant_id === exchange.tenant_id,
      );
      if (!invitedMembership) {
        throw new Error("The accepted workspace is not available in your active memberships.");
      }

      tenantContextStore.setTenantId(exchange.tenant_id);
      const tenantContext = await apiRequest<TenantContext>("/auth/tenant-context", {
        headers: { "X-Tenant-ID": exchange.tenant_id },
        onUnauthorizedRedirectTo: false,
      });
      if (tenantContext.role === "customer") {
        throw new Error("Customer role is not valid for staff invitation acceptance.");
      }

      setFlowState("success");
      const landingPath = roleLandingPath(tenantContext.role);
      setSuccessLandingPath(landingPath);
      clearSuccessRedirect();
      successRedirectTimeout.current = window.setTimeout(() => {
        successRedirectTimeout.current = null;
        router.replace(landingPath);
      }, 600);
    } catch (exchangeError) {
      tokenStore.clear();
      tenantContextStore.clear();
      setFlowState(verifiedEmail ? "auth" : "verification");
      setError(invitationMessage(exchangeError));
    } finally {
      setBusy(false);
    }
  }

  async function handleSignIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setVerificationNote(null);
    try {
      const user = await signInFirebaseInvitee(email.trim(), password);
      setFirebaseUser(user);
      if (hasWrongEmail(user.email)) {
        showWrongAccount(user.email);
        return;
      }
      if (!user.emailVerified) {
        setFlowState("verification");
        setVerificationNote("Verify this email before accepting the invitation.");
        return;
      }
      await finishExchange(undefined, true);
    } catch (authError) {
      setError(firebaseMessage(authError));
    } finally {
      setBusy(false);
    }
  }

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setVerificationNote(null);
    if (fullName.trim().length < 2) {
      setError("Enter your full name before creating the account.");
      return;
    }
    if (password.length < 8) {
      setError("Password must contain at least 8 characters.");
      return;
    }

    setBusy(true);
    try {
      const user = await createFirebaseInvitee(email.trim(), password);
      setFirebaseUser(user);
      if (hasWrongEmail(user.email)) {
        showWrongAccount(user.email);
        return;
      }
      setFlowState("verification");
      setVerificationNote("Verification email sent. Open it, verify your email, then return here.");
    } catch (authError) {
      setError(firebaseMessage(authError));
    } finally {
      setBusy(false);
    }
  }

  async function checkVerification() {
    setBusy(true);
    setError(null);
    setVerificationNote("Checking your email verification status…");
    try {
      const user = await refreshFirebaseInvitee();
      if (!user) {
        setFirebaseUser(null);
        setFlowState("auth");
        setError("Your sign-in session ended. Sign in again to continue.");
        return;
      }
      setFirebaseUser(user);
      if (showWrongAccount(user.email)) {
        return;
      }
      if (!user.emailVerified) {
        setVerificationNote("Email is not verified yet. Complete the verification link, then check again.");
        return;
      }
      setVerificationNote("Email verified. Accepting your invitation…");
      await finishExchange(mode === "create" ? fullName : undefined, true);
    } catch (verificationError) {
      setError(firebaseMessage(verificationError));
    } finally {
      setBusy(false);
    }
  }

  async function resendVerification() {
    setBusy(true);
    setError(null);
    try {
      await resendFirebaseVerification();
      setVerificationNote("A new verification email was sent.");
    } catch (verificationError) {
      setError(firebaseMessage(verificationError));
    } finally {
      setBusy(false);
    }
  }

  async function switchAccount() {
    setBusy(true);
    try {
      await signOutFirebaseIfConfigured();
    } finally {
      tokenStore.clear();
      tenantContextStore.clear();
      setFirebaseUser(null);
      setFlowState("auth");
      setError(null);
      setVerificationNote(null);
      setWrongAccount(null);
      setBusy(false);
    }
  }

  if (!invitationToken) {
    return (
      <main className="grid min-h-screen place-items-center p-6">
        <div className="w-full max-w-md rounded-2xl border border-border bg-surface p-7 shadow-xs">
          <p className="eyebrow">Staff invitation</p>
          <h1 className="mt-2 text-2xl font-extrabold">Invitation link is incomplete</h1>
          <p className="mt-3 text-sm text-muted">
            The secure invitation token is missing. Open the complete invitation link you received or ask an administrator for a new one.
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="grid min-h-screen lg:grid-cols-[.9fr_1.1fr]">
      <section className="relative hidden overflow-hidden bg-[#18181B] p-12 text-white lg:flex lg:flex-col lg:justify-between dark:bg-[#1E2024]">
        <div className="flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-xl bg-[#57c7a7] text-[#071510]"><LockKeyhole /></span>
          <span className="text-lg font-extrabold">SupportOps by Supgent</span>
        </div>
        <div className="max-w-lg">
          <p className="eyebrow text-[#57c7a7]">Secure staff onboarding</p>
          <h1 className="mt-4 text-4xl font-extrabold leading-tight">Accept your workspace invitation.</h1>
          <p className="mt-5 text-base leading-7 text-white/60">
            SupportOps verifies your identity, then determines your workspace, role, and permissions from the invitation.
          </p>
        </div>
        <p className="text-xs text-white/35">Invitation tokens are one-time credentials.</p>
      </section>

      <section className="grid place-items-center p-6 sm:p-12">
        <div className="w-full max-w-lg">
          <p className="eyebrow">Staff invitation</p>
          <h2 className="mt-2 text-3xl font-extrabold tracking-tight">Join SupportOps</h2>

          <div className="mt-5 rounded-2xl border border-border bg-surface p-5">
            {preview ? (
              <>
                <p className="text-sm text-muted">You&apos;re invited to join</p>
                <h3 className="mt-1 text-xl font-bold">{preview.workspace_name}</h3>
                <dl className="mt-4 grid gap-3 text-sm">
                  <div>
                    <dt className="text-muted">Role</dt>
                    <dd className="font-semibold">{formatInviteRole(preview.role)}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Invited email</dt>
                    <dd className="font-semibold">{preview.invited_email}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Invitation expires</dt>
                    <dd className="font-semibold">{new Date(preview.expires_at).toLocaleString()}</dd>
                  </div>
                </dl>
              </>
            ) : (
              <p className="text-sm text-muted">{previewError ?? "Loading invitation details…"}</p>
            )}
          </div>

          {error && (
            <div role="alert" className="mt-5 rounded-xl bg-red-50 p-4 text-sm text-red-800 dark:bg-red-950 dark:text-red-200">
              {error}
            </div>
          )}

          {wrongAccount && (
            <div role="alert" className="mt-5 rounded-xl bg-amber-50 p-4 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-100">
              <p className="font-semibold">Use the invited email to continue.</p>
              <p className="mt-2">This invitation was sent to: <strong>{wrongAccount.invited}</strong></p>
              <p>You&apos;re currently signed in as: <strong>{wrongAccount.current}</strong></p>
              <p className="mt-2">Please sign out and continue with the invited email.</p>
              <button className="secondary-btn mt-4" type="button" onClick={switchAccount} disabled={busy}>
                Sign out and continue
              </button>
            </div>
          )}

          {flowState === "success" && (
            <div className="mt-6 rounded-2xl border border-border bg-surface p-6">
              <CheckCircle2 className="h-8 w-8" />
              <h3 className="mt-4 text-xl font-bold">Invitation accepted</h3>
              <p className="mt-2 text-sm text-muted">
                You&apos;ve joined {preview?.workspace_name ?? "your workspace"} as {formatInviteRole(preview?.role ?? "support_agent")}.
              </p>
              <button className="primary-btn mt-5" type="button" onClick={() => navigateToWorkspace(successLandingPath)}>
                Go to workspace
              </button>
            </div>
          )}

          {flowState === "exchanging" && (
            <div className="mt-6 rounded-2xl border border-border bg-surface p-6">
              <p className="font-bold">Accepting invitation…</p>
              <p className="mt-2 text-sm text-muted">SupportOps is setting up your workspace access from the verified invitation.</p>
            </div>
          )}

          {flowState === "verification" && firebaseUser && (
            <div className="mt-6 rounded-2xl border border-border bg-surface p-6">
              <MailCheck className="h-8 w-8" />
              <h3 className="mt-4 text-xl font-bold">Verify your email</h3>
              <p className="mt-2 text-sm text-muted">
                Signed in as <strong>{firebaseUser.email ?? "your account"}</strong>. The invitation cannot be accepted until this email is verified.
              </p>
              {verificationNote && <p className="mt-3 text-sm">{verificationNote}</p>}
              <div className="mt-5 flex flex-wrap gap-3">
                <button className="button-primary" type="button" onClick={checkVerification} disabled={busy}>
                  {busy ? "Checking…" : "I verified my email"}
                </button>
                <button className="button-secondary" type="button" onClick={resendVerification} disabled={busy}>
                  Resend verification
                </button>
                <button className="button-secondary" type="button" onClick={switchAccount} disabled={busy}>
                  Use another account
                </button>
              </div>
            </div>
          )}

          {flowState === "auth" && firebaseUser?.emailVerified && (
            <div className="mt-6 rounded-2xl border border-border bg-surface p-5">
                  <p className="text-sm font-bold">Account already signed in</p>
              <p className="mt-1 text-sm text-muted">{firebaseUser.email}</p>
              <div className="mt-4 flex gap-3">
                <button className="button-primary" type="button" onClick={() => finishExchange(mode === "create" ? fullName : undefined, true)} disabled={busy}>
                  Continue with this account
                </button>
                <button className="button-secondary" type="button" onClick={switchAccount} disabled={busy}>
                  Switch account
                </button>
              </div>
            </div>
          )}

          {flowState === "auth" && !firebaseUser?.emailVerified && (
            <>
              <div className="mt-6 grid grid-cols-2 gap-2 rounded-xl bg-[var(--surface-2)] p-1">
                <button
                  type="button"
                  className={mode === "signin" ? "button-primary" : "button-secondary"}
                  onClick={() => { setMode("signin"); setError(null); }}
                >
                  Sign in
                </button>
                <button
                  type="button"
                  className={mode === "create" ? "button-primary" : "button-secondary"}
                  onClick={() => { setMode("create"); setError(null); }}
                >
                  Create account
                </button>
              </div>

              <form className="mt-6 space-y-5" onSubmit={mode === "signin" ? handleSignIn : handleCreate}>
                {mode === "create" && (
                  <label className="block text-sm font-bold">
                    Full name
                    <input className="field mt-2" value={fullName} onChange={(event) => setFullName(event.target.value)} autoComplete="name" />
                  </label>
                )}
                <label className="block text-sm font-bold">
                  Email address
                  <input className="field mt-2" type="email" required value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" />
                </label>
                <label className="block text-sm font-bold">
                  Password
                  <input className="field mt-2" type="password" required minLength={8} value={password} onChange={(event) => setPassword(event.target.value)} autoComplete={mode === "signin" ? "current-password" : "new-password"} />
                </label>
                <button className="button-primary w-full" disabled={busy}>
                  {busy ? "Working…" : mode === "signin" ? "Sign in and accept" : "Create account"}
                </button>
              </form>

              {mode === "create" && (
                <div className="mt-5 flex gap-3 rounded-xl border border-border bg-surface p-4 text-sm text-muted">
                  <UserPlus className="mt-0.5 h-5 w-5 shrink-0" />
                  <p>After account creation, we will send a verification email. Verification is required before SupportOps can accept the invitation.</p>
                </div>
              )}
            </>
          )}
        </div>
      </section>
    </main>
  );
}

function formatInviteRole(role: string) {
  return {
    support_agent: "Support Agent",
    supervisor: "Supervisor",
    administrator: "Administrator",
  }[role] ?? role.replace(/_/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}
