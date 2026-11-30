import type { CurrentUser } from "@/types/domain";

export type DashboardRoleMode = "administrator" | "supervisor" | "support_agent";

export function getDashboardRoleMode(
  role: CurrentUser["role"] | null | undefined,
): DashboardRoleMode {
  if (role === "administrator") return "administrator";
  if (role === "supervisor") return "supervisor";
  return "support_agent";
}

export function isOperationalExecutionMode(mode: DashboardRoleMode) {
  return mode === "supervisor" || mode === "support_agent";
}
