import type {
  ReactNode,
} from "react";

import Link from "next/link";

import { AuthBrandPanel } from "@/components/auth/auth-brand-panel";
import { SupGentLogo } from "@/components/brand/supgent-logo";

type AuthShellProps = {
  eyebrow?: string;
  title: string;
  description?: string;

  children: ReactNode;

  footer?: ReactNode;

  backHref?: string;
  backLabel?: string;

  maxWidth?:
    | "sm"
    | "md"
    | "lg";

  showBrandPanel?: boolean;
};

const widthClasses = {
  sm: "max-w-[400px]",
  md: "max-w-[440px]",
  lg: "max-w-[520px]",
};

export function AuthShell({
  eyebrow,
  title,
  description,
  children,
  footer,
  backHref,
  backLabel = "Back",
  maxWidth = "md",
  showBrandPanel = true,
}: AuthShellProps) {
  return (
    <main className="auth-page">
      <div
        className={
          showBrandPanel
            ? "auth-shell-grid"
            : "auth-shell-single"
        }
      >
        {showBrandPanel && (
          <AuthBrandPanel />
        )}

        <section className="auth-content-panel">
          <div
            className={`auth-content ${widthClasses[maxWidth]}`}
          >
            {/* Mobile brand */}

            <div className="auth-mobile-brand lg:hidden">
              <SupGentLogo markClassName="h-8 w-8" />
            </div>

            {/* Back link */}

            {backHref && (
              <Link
                href={backHref}
                className="auth-back-link"
              >
                ← {backLabel}
              </Link>
            )}

            {/* Heading */}

            <header
              className={
                backHref
                  ? "mt-7"
                  : "mt-0"
              }
            >
              {eyebrow && (
                <p className="auth-eyebrow">
                  {eyebrow}
                </p>
              )}

              <h1 className="auth-title">
                {title}
              </h1>

              {description && (
                <p className="auth-description">
                  {description}
                </p>
              )}
            </header>

            {/* Route content */}

            <div className="mt-8">
              {children}
            </div>

            {/* Footer */}

            {footer && (
              <div className="auth-footer">
                {footer}
              </div>
            )}
          </div>
        </section>
      </div>
    </main>
  );
}
