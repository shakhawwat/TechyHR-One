"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { apiRequest } from "@/lib/api/client";
import {
  STAFF_SESSION_CHANGED_EVENT,
  tenantContextStore,
  tokenStore,
} from "@/lib/api/auth";
import {
  signOutFirebaseIfConfigured,
  subscribeToFirebaseIdToken,
} from "@/lib/firebase/session";
import type {
  AuthenticatedUser,
  CurrentUser,
  TenantContext,
  TenantHandoff,
  TenantMembershipOption,
  TenantRole,
} from "@/types/domain";

type AuthStatus = "authenticated" | "unauthenticated" | "loading";

type ActiveTenant = {
  id: string;
  slug: string;
  status: TenantContext["tenant_status"];
};

type ActiveMembership = {
  id: string;
  role: TenantRole;
};

type AuthContextValue = {
  user: CurrentUser | null;
  tenantContext: TenantContext | null;
  tenant: ActiveTenant | null;
  membership: ActiveMembership | null;
  role: TenantRole | null;
  permissions: string[];
  tenantOptions: TenantMembershipOption[];
  requiresTenantSelection: boolean;
  noWorkspace: boolean;
  selectTenant: (tenantId: string) => void;
  loading: boolean;
  status: AuthStatus;
  token: string | null;
  logout: () => void;
};

const AuthContext = createContext<AuthContextValue>({
  user: null,
  tenantContext: null,
  tenant: null,
  membership: null,
  role: null,
  permissions: [],
  tenantOptions: [],
  requiresTenantSelection: false,
  noWorkspace: false,
  selectTenant: () => undefined,
  loading: true,
  status: "loading",
  token: null,
  logout: () => undefined,
});

function isAuthenticatedQuery(queryKey: readonly unknown[]) {
  const root = queryKey[0];
  return root !== "auth" && root !== "customer";
}

function roleLandingPath(role: TenantRole) {
  if (role === "support_agent") return "/dashboard/tickets";
  if (role === "supervisor" || role === "administrator") return "/dashboard";
  return "/forbidden";
}

function isAllowedDashboardPath(pathname: string, role: TenantRole) {
  if (role === "support_agent") return pathname.startsWith("/dashboard/tickets");
  if (role === "supervisor") return !pathname.startsWith("/dashboard/evaluations");
  if (role === "administrator") return pathname.startsWith("/dashboard");
  return false;
}

function isAuthError(error: unknown): boolean {
  if (error && typeof error === "object" && "status" in error) {
    const status = (error as { status: unknown }).status;
    return status === 401 || status === 403 || status === 409;
  }
  return false;
}

function isUnauthenticatedError(error: unknown): boolean {
  if (error && typeof error === "object" && "status" in error) {
    const status = (error as { status: unknown }).status;
    return status === 401;
  }
  return false;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const [token, setToken] = useState<string | null>(() => tokenStore.get() || null);
  const [selectedTenantId, setSelectedTenantId] = useState<string | null>(
    () => tenantContextStore.getTenantId(),
  );
  const previousIdentity = useRef<string | null>(null);

  useEffect(() => {
    const syncStaffSession = () => {
      const nextToken = tokenStore.get() || null;
      setToken((currentToken) => {
        if (currentToken !== nextToken) {
          void queryClient.cancelQueries({
            predicate: (query) => isAuthenticatedQuery(query.queryKey),
          });
          queryClient.removeQueries({
            predicate: (query) => isAuthenticatedQuery(query.queryKey),
          });
          previousIdentity.current = null;
          setSelectedTenantId(tenantContextStore.getTenantId());
        }
        return nextToken;
      });
    };

    const handleStorage = (event: StorageEvent) => {
      if (
        event.key === "supportops.staff.session"
        || event.key === "supportops.session"
      ) {
        syncStaffSession();
      }
    };

    window.addEventListener(STAFF_SESSION_CHANGED_EVENT, syncStaffSession);
    window.addEventListener("storage", handleStorage);
    return () => {
      window.removeEventListener(STAFF_SESSION_CHANGED_EVENT, syncStaffSession);
      window.removeEventListener("storage", handleStorage);
    };
  }, [queryClient]);

  useEffect(() => {
    const unsubscribe = subscribeToFirebaseIdToken((firebaseToken) => {
      if (!firebaseToken || firebaseToken === tokenStore.get()) return;
      tokenStore.set(firebaseToken);
    });
    return unsubscribe;
  }, []);

  const me = useQuery({
    queryKey: ["auth", "me", token],
    queryFn: () => apiRequest<AuthenticatedUser>("/auth/me"),
    enabled: Boolean(token),
    retry: false,
    staleTime: 5 * 60_000,
  });

  const memberships = useQuery({
    queryKey: ["auth", "tenant-memberships", token, me.data?.user.id],
    queryFn: () => apiRequest<TenantHandoff>("/auth/tenant-memberships"),
    enabled: Boolean(token && me.data?.user),
    retry: false,
    staleTime: 5 * 60_000,
  });

  const tenantOptions = (memberships.data?.memberships ?? []).filter(
    (membership) => membership.role !== "customer",
  );
  const availableTenantIds = new Set(
    tenantOptions.map((membership) => membership.tenant_id),
  );
  const resolvedTenantId =
    selectedTenantId && availableTenantIds.has(selectedTenantId)
      ? selectedTenantId
      : tenantOptions.length === 1
        ? tenantOptions[0].tenant_id
        : null;

  const tenant = useQuery({
    queryKey: ["auth", "tenant-context", token, me.data?.user.id, resolvedTenantId],
    queryFn: async () => {
      const context = await apiRequest<TenantContext>("/auth/tenant-context", {
        headers: resolvedTenantId
          ? {
              "X-Tenant-ID": resolvedTenantId,
            }
          : undefined,
      });
      tenantContextStore.setInMemoryTenantId(context.tenant_id);
      return context;
    },
    enabled: Boolean(
      token
      && me.data?.user
      && memberships.data
      && resolvedTenantId,
    ),
    retry: false,
    staleTime: 5 * 60_000,
  });

  const isMembershipsForbidden =
    memberships.isError &&
    memberships.error &&
    typeof memberships.error === "object" &&
    "status" in memberships.error &&
    memberships.error.status === 403;

  const isTenantForbidden =
    tenant.isError &&
    tenant.error &&
    typeof tenant.error === "object" &&
    "status" in tenant.error &&
    tenant.error.status === 403;

  const isTenantConflict =
    tenant.isError &&
    tenant.error &&
    typeof tenant.error === "object" &&
    "status" in tenant.error &&
    tenant.error.status === 409;

  const noWorkspace =
    (Boolean(memberships.data) && tenantOptions.length === 0) ||
    isMembershipsForbidden ||
    (isTenantForbidden && tenantOptions.length <= 1);

  const requiresTenantSelection =
    (tenantOptions.length > 1 || isTenantConflict) && !resolvedTenantId;

  const logout = () => {
    void queryClient.cancelQueries();
    void signOutFirebaseIfConfigured().catch(() => undefined);
    tokenStore.clear();
    setToken(null);
    previousIdentity.current = null;
    queryClient.clear();
    router.replace("/login");
  };

  const selectTenant = (tenantId: string) => {
    tenantContextStore.setTenantId(tenantId);
    setSelectedTenantId(tenantId);
    void queryClient.cancelQueries({
      predicate: (query) => isAuthenticatedQuery(query.queryKey),
    });
    queryClient.removeQueries({
      predicate: (query) => isAuthenticatedQuery(query.queryKey),
    });
    previousIdentity.current = null;
  };

  const tenantContext = tenant.data ?? null;
  const activeRole: TenantRole | null = tenantContext?.role ?? null;

  useEffect(() => {
    if (tenantContext) {
      tenantContextStore.setTenantId(tenantContext.tenant_id);
    } else if (noWorkspace) {
      tenantContextStore.clear();
    }
  }, [noWorkspace, tenantContext]);

  useEffect(() => {
    if (me.isError && (isUnauthenticatedError(me.error) || (me.error && typeof me.error === "object" && "status" in me.error && me.error.status === 403))) {
      setTimeout(() => logout(), 0);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [me.isError, me.error]);

  useEffect(() => {
    if (memberships.isError && isUnauthenticatedError(memberships.error)) {
      setTimeout(() => logout(), 0);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [memberships.isError, memberships.error]);

  useEffect(() => {
    if (tenant.isError && isUnauthenticatedError(tenant.error)) {
      setTimeout(() => logout(), 0);
    } else if (isTenantConflict || (isTenantForbidden && tenantOptions.length > 1)) {
      tenantContextStore.clear();
      setTimeout(() => setSelectedTenantId(null), 0);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tenant.isError, tenant.error, isTenantConflict, isTenantForbidden, tenantOptions.length]);

  useEffect(() => {
    if (!token) {
      queryClient.clear();
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [pathname, queryClient, router, token]);

  useEffect(() => {
    if (!me.data?.user || !token || !activeRole) return;
    if (!tenantContext) return;

    const nextIdentity = [
      token,
      me.data.user.id,
      tenantContext?.tenant_id ?? "customer",
      activeRole,
    ].join(":");
    if (previousIdentity.current === null) {
      previousIdentity.current = nextIdentity;
      return;
    }

    if (previousIdentity.current !== nextIdentity) {
      previousIdentity.current = nextIdentity;
      void queryClient.cancelQueries({
        predicate: (query) => isAuthenticatedQuery(query.queryKey),
      });
      queryClient.removeQueries({
        predicate: (query) => isAuthenticatedQuery(query.queryKey),
      });
      router.replace(roleLandingPath(activeRole));
    }
  }, [activeRole, me.data?.user, queryClient, router, tenantContext, token]);

  useEffect(() => {
    if (!me.data?.user || !token || !activeRole) return;
    if (!tenantContext) return;
    if (!isAllowedDashboardPath(pathname, activeRole)) {
      router.replace(roleLandingPath(activeRole));
    }
  }, [activeRole, me.data?.user, pathname, router, tenantContext, token]);

  const meError = me.error;
  const membershipsError = memberships.error;
  const tenantError = tenant.error;

  const hasTransientError =
    (me.isError && !isAuthError(meError)) ||
    (memberships.isError && !isAuthError(membershipsError)) ||
    (tenant.isError && !isAuthError(tenantError));

  const isLoading = !token || me.isLoading || (!me.data && !me.isError);
  const isTenantLoading =
    Boolean(token && me.data?.user)
    && (
      memberships.isLoading
      || (!memberships.data && !memberships.isError)
      || (!noWorkspace && !requiresTenantSelection && tenant.isLoading && !tenant.data)
    );
  
  if (hasTransientError) {
    return (
      <div className="grid min-h-screen place-items-center p-6">
        <div className="max-w-md rounded-2xl border border-border bg-surface p-6 text-center shadow-xs">
          <h1 className="text-lg font-bold">Temporary Connection Issue</h1>
          <p className="mt-2 text-sm text-muted">
            We are having trouble connecting to the SupportOps servers. This could be a transient network issue.
          </p>
          <div className="mt-5 flex justify-center gap-3">
            <button
              className="button-primary"
              onClick={() => {
                if (me.isError) void me.refetch();
                if (memberships.isError) void memberships.refetch();
                if (tenant.isError) void tenant.refetch();
              }}
            >
              Retry Connection
            </button>
            <button className="button-secondary" onClick={logout}>
              Sign out
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (isLoading || isTenantLoading) {
    return (
      <div className="grid min-h-screen place-items-center">
        <div className="flex items-center gap-3 text-sm text-muted">
          <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-[var(--accent)]" />
          Establishing secure session
        </div>
      </div>
    );
  }

  if (noWorkspace) {
    return (
      <div className="grid min-h-screen place-items-center p-6">
        <div className="max-w-md rounded-2xl border border-border bg-surface p-6 text-center shadow-xs">
          <h1 className="text-lg font-bold">No workspace available</h1>
          <p className="mt-2 text-sm text-muted">
            Your account is authenticated but has no active workspace access.
            Create a company workspace or ask an administrator to invite you.
          </p>
          <div className="mt-5 grid gap-3">
            <Link className="button-primary justify-center" href="/onboarding/workspace">
              Create workspace
            </Link>
            <button className="button-secondary" onClick={logout}>
              Sign out
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (requiresTenantSelection) {
    return (
      <div className="grid min-h-screen place-items-center p-6">
        <div className="w-full max-w-lg rounded-2xl border border-border bg-surface p-6 shadow-xs">
          <p className="eyebrow">Workspace selection required</p>
          <h1 className="mt-2 text-xl font-bold">Choose your active workspace</h1>
          <p className="mt-2 text-sm text-muted">
            This account belongs to multiple workspaces. Select one before
            opening workspace operations.
          </p>
          <div className="mt-5 grid gap-2">
            {tenantOptions.map((option) => (
              <button
                key={option.tenant_id}
                type="button"
                className="button-secondary justify-between"
                onClick={() => selectTenant(option.tenant_id)}
              >
                <span>{option.tenant_slug}</span>
                <span className="text-xs text-muted">{option.role.replace(/_/g, " ")}</span>
              </button>
            ))}
          </div>
          <button className="mt-5 text-xs text-muted underline" onClick={logout}>
            Sign out
          </button>
        </div>
      </div>
    );
  }

  const activeTenant = tenantContext
    ? {
        id: tenantContext.tenant_id,
        slug: tenantContext.tenant_slug,
        status: tenantContext.tenant_status,
      }
    : null;
  const activeMembership = tenantContext
    ? {
        id: tenantContext.membership_id,
        role: tenantContext.role,
      }
    : null;

  return (
    <AuthContext.Provider value={{ 
      user: me.data?.user ?? null,
      tenantContext,
      tenant: activeTenant,
      membership: activeMembership,
      role: activeRole,
      permissions: tenantContext?.permissions ?? [],
      tenantOptions,
      requiresTenantSelection,
      noWorkspace,
      selectTenant,
      loading: false, 
      status: "authenticated",
      token,
      logout 
    }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
