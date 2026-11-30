"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { getPlatformAccess } from "@/lib/api/platform";
import { tokenStore } from "@/lib/api/auth";


function isStatus(error: unknown, status: number) {
  return Boolean(
    error
      && typeof error === "object"
      && "status" in error
      && error.status === status,
  );
}


export function PlatformShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const token = tokenStore.get();
  const access = useQuery({
    queryKey: ["platform", "access", token],
    queryFn: getPlatformAccess,
    enabled: Boolean(token),
    retry: false,
  });

  useEffect(() => {
    if (!token) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [pathname, router, token]);

  useEffect(() => {
    if (access.isError) {
      if (isStatus(access.error, 401)) {
        router.replace(`/login?next=${encodeURIComponent(pathname)}`);
      } else if (isStatus(access.error, 403)) {
        router.replace("/forbidden");
      }
    }
  }, [access.error, access.isError, pathname, router]);

  if (!token || access.isLoading || (!access.data && !access.isError)) {
    return (
      <div className="grid min-h-screen place-items-center">
        <div className="flex items-center gap-3 text-sm text-muted">
          <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-[var(--accent)]" />
          Verifying platform access
        </div>
      </div>
    );
  }

  if (access.isError) {
    return (
      <div className="grid min-h-screen place-items-center p-6">
        <div className="panel max-w-md p-6 text-center">
          <h1 className="text-lg font-bold">Platform access unavailable</h1>
          <p className="mt-2 text-sm text-muted">
            We could not verify your SupportOps platform-console access.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[var(--background)] text-[var(--foreground)]">
      <aside className="fixed inset-y-0 left-0 hidden w-72 border-r border-border bg-sidebar p-6 text-sidebar-text lg:block">
        <p className="eyebrow text-[#91aaa1]">SupportOps</p>
        <h1 className="mt-2 text-xl font-black tracking-tight">
          Platform Console
        </h1>
        <nav className="mt-8 grid gap-2 text-sm">
          <Link className="rounded-xl px-3 py-2 hover:bg-white/10" href="/platform">
            Overview
          </Link>
          <Link className="rounded-xl px-3 py-2 hover:bg-white/10" href="/platform/companies">
            Companies
          </Link>
          <Link className="rounded-xl px-3 py-2 hover:bg-white/10" href="/dashboard">
            Tenant app
          </Link>
        </nav>
        <p className="mt-8 rounded-2xl border border-white/10 p-3 text-xs text-[#91aaa1]">
          Platform access is global SupportOps operator access. It is separate
          from tenant administrator permissions.
        </p>
      </aside>
      <main className="min-h-screen p-5 lg:ml-72 lg:p-8">
        {children}
      </main>
    </div>
  );
}
