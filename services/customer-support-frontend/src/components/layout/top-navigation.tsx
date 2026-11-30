"use client";

import { RoleAwareSidebar } from "@/components/layout/role-aware-sidebar";

/**
 * Kept as a compatibility export for older imports while the authenticated
 * product shell now uses the left sidebar directly.
 */
export function TopNavigation() {
  return <RoleAwareSidebar />;
}
