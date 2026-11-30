"use client";

import React from "react";
import { usePathname } from "next/navigation";
import { RoleAwareSidebar } from "@/components/layout/role-aware-sidebar";

function getContainerClass(pathname: string) {
  if (pathname.startsWith("/dashboard/tickets")) {
    return "w-full px-4 py-5 sm:px-5 lg:px-7 lg:py-6";
  }

  return "w-full px-4 py-5 sm:px-5 lg:px-7 lg:py-6";
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <div className="min-h-screen bg-background text-foreground">
      <RoleAwareSidebar />
      <main className="min-w-0 lg:pl-[240px]">
        <div className={getContainerClass(pathname)}>
          {children}
        </div>
      </main>
    </div>
  );
}
