"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import {
  Eye,
  EyeOff,
  Loader2,
  MailCheck,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { AuthShell } from "@/components/auth/auth-shell";

import { apiRequest } from "@/lib/api/client";
import { tokenStore } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/errors";
import { safeInternalAppPath } from "@/lib/auth/navigation";
import { FirebaseClientConfigurationError } from "@/lib/firebase/client";

import {
  getFreshFirebaseIdToken,
  refreshFirebaseStaff,
  resendFirebaseVerification,
  signInFirebaseStaff,
} from "@/lib/firebase/session";

import type { TenantHandoff } from "@/types/domain";

const loginSchema = z.object({
  email: z
    .string()
    .email("Enter a valid email address"),

  password: z
    .string()
    .min(
      8,
      "Password must contain at least 8 characters",
    ),
});

type LoginValues =
  z.infer<typeof loginSchema>;

function firebaseSignInMessage(
  error: unknown,
): string {
  if (
    error instanceof
    FirebaseClientConfigurationError
  ) {
    return "Staff sign-in is not configured. Contact an administrator.";
  }

  if (
    error &&
    typeof error === "object" &&
    "code" in error
  ) {
    const code = String(
      (
        error as {
          code: unknown;
        }
      ).code,
    );

    if (
      code ===
        "auth/invalid-credential" ||
      code ===
        "auth/user-not-found" ||
      code ===
        "auth/wrong-password"
    ) {
      return "The email or password is incorrect.";
    }

    if (
      code ===
      "auth/too-many-requests"
    ) {
      return "Too many sign-in attempts. Try again later.";
    }

    if (
      code ===
      "auth/network-request-failed"
    ) {
      return "Account sign-in is currently unreachable.";
    }
  }

  if (error instanceof ApiError) {
    if (error.status === 0) {
      return "The API is unavailable. Confirm the backend is running on port 8000.";
    }

    if (
      error.status === 401 ||
      error.status === 403
    ) {
      return "We couldn't sign you in to this SupGent workspace.";
    }
  }

  return error instanceof Error
    ? error.message
    : "Unable to sign in.";
}

export default function LoginPage() {
  const router = useRouter();

  const [
    visible,
    setVisible,
  ] = useState(false);

  const [
    verificationRequired,
    setVerificationRequired,
  ] = useState(false);

  const [
    verificationEmail,
    setVerificationEmail,
  ] = useState<string | null>(
    null,
  );

  const [
    verificationMessage,
    setVerificationMessage,
  ] = useState<string | null>(
    null,
  );

  const [
    checkingVerification,
    setCheckingVerification,
  ] = useState(false);

  const form =
    useForm<LoginValues>({
      resolver:
        zodResolver(
          loginSchema,
        ),

      defaultValues: {
        email: "",
        password: "",
      },
    });

  async function finishSupportOpsLogin() {
    const firebaseIdToken =
      await getFreshFirebaseIdToken();

    tokenStore.set(
      firebaseIdToken,
    );

    try {
      await apiRequest<TenantHandoff>(
        "/auth/tenant-memberships",
      );

      const next =
        new URLSearchParams(
          window.location.search,
        ).get("next");

      router.replace(
        safeInternalAppPath(
          next,
        ) ??
          "/dashboard",
      );
    } catch (error) {
      tokenStore.clear();

      throw error;
    }
  }

  async function submit(
    values: LoginValues,
  ) {
    try {
      form.clearErrors(
        "root",
      );

      setVerificationMessage(
        null,
      );

      const firebaseUser =
        await signInFirebaseStaff(
          values.email,
          values.password,
        );

      if (
        !firebaseUser.emailVerified
      ) {
        tokenStore.clear();

        setVerificationEmail(
          firebaseUser.email ??
            values.email,
        );

        setVerificationRequired(
          true,
        );

        return;
      }

      setVerificationRequired(
        false,
      );

      await finishSupportOpsLogin();
    } catch (error) {
      tokenStore.clear();

      form.setError(
        "root",
        {
          message:
            firebaseSignInMessage(
              error,
            ),
        },
      );
    }
  }

  async function resendVerification() {
    try {
      setVerificationMessage(
        null,
      );

      await resendFirebaseVerification();

      setVerificationMessage(
        "Verification email sent. Check your inbox, then return here.",
      );
    } catch (error) {
      setVerificationMessage(
        firebaseSignInMessage(
          error,
        ),
      );
    }
  }

  async function checkVerification() {
    setCheckingVerification(
      true,
    );

    setVerificationMessage(
      null,
    );

    try {
      const firebaseUser =
        await refreshFirebaseStaff();

      if (!firebaseUser) {
        setVerificationRequired(
          false,
        );

        form.setError(
          "root",
          {
            message:
              "Your sign-in session ended. Sign in again.",
          },
        );

        return;
      }

      if (
        !firebaseUser.emailVerified
      ) {
        setVerificationMessage(
          "Your email is still unverified. Open the verification link and try again.",
        );

        return;
      }

      await finishSupportOpsLogin();

      setVerificationRequired(
        false,
      );
    } catch (error) {
      tokenStore.clear();

      setVerificationMessage(
        firebaseSignInMessage(
          error,
        ),
      );
    } finally {
      setCheckingVerification(
        false,
      );
    }
  }

  return (
    <AuthShell
      eyebrow="Secure access"
      title={
        verificationRequired
          ? "Verify your email"
          : "Welcome back"
      }
      description={
        verificationRequired
          ? `Complete email verification to continue${verificationEmail ? ` as ${verificationEmail}` : ""}.`
          : "Sign in to continue to your SupGent workspace."
      }
      footer={
        !verificationRequired ? (
          <>
            New to SupGent?{" "}
            <Link
              className="auth-link"
              href="/signup"
            >
              Create an account
            </Link>
          </>
        ) : undefined
      }
    >
      {verificationRequired ? (
        <div className="auth-status auth-status-accent">
          <div className="flex items-start gap-3">
            <div className="grid h-10 w-10 shrink-0 place-items-center rounded-[11px] bg-[var(--accent-soft)] text-[var(--accent)]">
              <MailCheck
                size={18}
              />
            </div>

            <div className="min-w-0">
              <h2 className="text-[14px] font-bold text-foreground">
                Check your inbox
              </h2>

              <p className="mt-1 text-[12px] leading-5 text-muted">
                SupGent will not
                connect an
                unverified email
                to a staff
                identity.
              </p>
            </div>
          </div>

          {verificationMessage && (
            <div
              role="status"
              className="mt-4 rounded-[11px] bg-[var(--surface-2)] px-3 py-2.5 text-[12px] leading-5 text-foreground"
            >
              {
                verificationMessage
              }
            </div>
          )}

          <div className="mt-5 grid gap-3">
            <button
              type="button"
              className="auth-primary-button"
              disabled={
                checkingVerification
              }
              onClick={() =>
                void checkVerification()
              }
            >
              {checkingVerification ? (
                <>
                  <Loader2
                    size={16}
                    className="animate-spin"
                  />

                  Checking…
                </>
              ) : (
                "I verified my email"
              )}
            </button>

            <button
              type="button"
              className="auth-secondary-button"
              onClick={() =>
                void resendVerification()
              }
            >
              Resend verification email
            </button>

            <button
              type="button"
              className="mt-1 text-center text-[11px] font-semibold text-muted transition hover:text-foreground"
              onClick={() => {
                setVerificationRequired(
                  false,
                );

                setVerificationMessage(
                  null,
                );
              }}
            >
              Sign in with a different account
            </button>
          </div>
        </div>
      ) : (
        <form
          className="auth-form"
          noValidate
          onSubmit={
            form.handleSubmit(
              submit,
            )
          }
        >
          {/* Email */}

          <div className="auth-field-group">
            <label
              className="auth-label"
              htmlFor="email"
            >
              Email address
            </label>

            <input
              id="email"
              className="auth-input"
              type="email"
              placeholder="you@company.com"
              autoComplete="email"
              {...form.register(
                "email",
              )}
            />

            {form.formState
              .errors.email && (
              <p className="auth-field-error">
                {
                  form
                    .formState
                    .errors
                    .email
                    .message
                }
              </p>
            )}
          </div>

          {/* Password */}

          <div className="auth-field-group">
            <div className="auth-field-header">
              <label
                className="auth-label"
                htmlFor="password"
              >
                Password
              </label>

              <Link
                className="auth-link text-[11px]"
                href="/account/recovery"
              >
                Forgot password?
              </Link>
            </div>

            <div className="auth-input-wrap">
              <input
                id="password"
                className="auth-input auth-input-with-action"
                type={
                  visible
                    ? "text"
                    : "password"
                }
                placeholder="Enter your password"
                autoComplete="current-password"
                {...form.register(
                  "password",
                )}
              />

              <button
                type="button"
                className="auth-field-action"
                onClick={() =>
                  setVisible(
                    (current) =>
                      !current,
                  )
                }
                aria-label={
                  visible
                    ? "Hide password"
                    : "Show password"
                }
              >
                {visible ? (
                  <EyeOff
                    size={17}
                  />
                ) : (
                  <Eye
                    size={17}
                  />
                )}
              </button>
            </div>

            {form.formState
              .errors.password && (
              <p className="auth-field-error">
                {
                  form
                    .formState
                    .errors
                    .password
                    .message
                }
              </p>
            )}
          </div>

          {/* Root error */}

          {form.formState
            .errors.root && (
            <div
              role="alert"
              className="auth-error-box"
            >
              {
                form
                  .formState
                  .errors
                  .root
                  .message
              }
            </div>
          )}

          {/* Submit */}

          <button
            className="auth-primary-button"
            disabled={
              form.formState
                .isSubmitting
            }
          >
            {form.formState
              .isSubmitting ? (
              <>
                <Loader2
                  size={16}
                  className="animate-spin"
                />

                Signing in…
              </>
            ) : (
              "Sign in"
            )}
          </button>
        </form>
      )}

      {!verificationRequired && (
        <p className="mt-5 text-[11px] leading-5 text-muted">
          Workspace, role,
          and permissions are
          resolved securely
          after sign-in.
        </p>
      )}
    </AuthShell>
  );
}
