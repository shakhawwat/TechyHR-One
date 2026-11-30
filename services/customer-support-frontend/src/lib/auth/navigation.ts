import type { TenantRole } from "@/types/domain";

const INTERNAL_ORIGIN = "https://supportops.internal";

export function roleLandingPath(role: TenantRole) {
  if (role === "support_agent") return "/dashboard/tickets";
  if (role === "supervisor" || role === "administrator") return "/dashboard";
  return "/forbidden";
}

export function safeInternalAppPath(next: string | null): string | null {
  if (!next || !next.startsWith("/") || next.startsWith("//")) return null;

  try {
    const url = new URL(next, INTERNAL_ORIGIN);
    if (url.origin !== INTERNAL_ORIGIN) return null;
    if (url.pathname !== "/dashboard" && !url.pathname.startsWith("/dashboard/")) {
      return null;
    }
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return null;
  }
}

export function safePostLoginPath(role: TenantRole, next: string | null) {
  const landing = roleLandingPath(role);
  const safeNext = safeInternalAppPath(next);
  if (!safeNext) return landing;

  const pathname = new URL(safeNext, INTERNAL_ORIGIN).pathname;
  if (role === "support_agent") {
    return pathname === "/dashboard/tickets" || pathname.startsWith("/dashboard/tickets/")
      ? safeNext
      : landing;
  }
  if (role === "supervisor") {
    return pathname === "/dashboard/evaluations" || pathname.startsWith("/dashboard/evaluations/")
      ? landing
      : safeNext;
  }
  if (role === "administrator") return safeNext;
  return landing;
}
