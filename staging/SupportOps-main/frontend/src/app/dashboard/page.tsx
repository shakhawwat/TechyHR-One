"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { SupportLeadBentoDashboard } from "@/components/dashboard/support-lead-bento";
import { AdminCompanyOverview } from "@/components/dashboard/admin-company-overview";
import { useAuth } from "@/providers/auth-provider";
import { getDashboardRoleMode } from "@/lib/presentation/role-ia";

export default function OverviewPage() {
  const router = useRouter();
  const { user, role } = useAuth();
  const roleMode = getDashboardRoleMode(role ?? user?.role);

  useEffect(() => {
    if (roleMode === "support_agent") {
      router.replace("/dashboard/tickets");
    }
  }, [roleMode, router]);

  if (roleMode === "administrator") {
    return <AdminCompanyOverview />;
  }

  if (roleMode === "supervisor") {
    return <SupportLeadBentoDashboard />;
  }

  return (
    <div className="grid min-h-[50vh] place-items-center">
      <div className="flex items-center gap-3 text-sm text-muted">
        <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-accent" />
        Opening your workspace
      </div>
    </div>
  );
}
