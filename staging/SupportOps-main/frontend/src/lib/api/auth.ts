const STAFF_TOKEN_KEY = "supportops.staff.session";
const CUSTOMER_TOKEN_KEY = "supportops.customer.session";
const LEGACY_STAFF_TOKEN_KEY = "supportops.session";
const ACTIVE_TENANT_ID_KEY = "supportops.active.tenant.id";

export const STAFF_SESSION_CHANGED_EVENT = "supportops:staff-session-changed";

function notifyStaffSessionChanged() {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(STAFF_SESSION_CHANGED_EVENT));
}

function createTokenStore(key: string) {
  return {
    get(): string | null {
      if (typeof window === "undefined") return null;
      return window.localStorage.getItem(key);
    },
    set(token: string) {
      if (typeof window !== "undefined") window.localStorage.setItem(key, token);
    },
    clear() {
      if (typeof window !== "undefined") window.localStorage.removeItem(key);
    },
  };
}

export const staffTokenStore = createTokenStore(STAFF_TOKEN_KEY);
export const customerTokenStore = createTokenStore(CUSTOMER_TOKEN_KEY);

export const tokenStore = {
  get(): string | null {
    if (typeof window === "undefined") return null;
    return staffTokenStore.get();
  },
  set(token: string) {
    staffTokenStore.set(token);
    if (typeof window !== "undefined") window.localStorage.removeItem(LEGACY_STAFF_TOKEN_KEY);
    tenantContextStore.clear();
    notifyStaffSessionChanged();
  },
  clear() {
    staffTokenStore.clear();
    if (typeof window !== "undefined") window.localStorage.removeItem(LEGACY_STAFF_TOKEN_KEY);
    tenantContextStore.clear();
    notifyStaffSessionChanged();
  },
};

let memoryActiveTenantId: string | null = null;

export const tenantContextStore = {
  getTenantId(): string | null {
    if (memoryActiveTenantId) return memoryActiveTenantId;
    if (typeof window === "undefined") return null;
    return window.localStorage.getItem(ACTIVE_TENANT_ID_KEY);
  },
  setTenantId(tenantId: string) {
    memoryActiveTenantId = tenantId;
    if (typeof window !== "undefined") {
      window.localStorage.setItem(ACTIVE_TENANT_ID_KEY, tenantId);
    }
  },
  setInMemoryTenantId(tenantId: string | null) {
    memoryActiveTenantId = tenantId;
  },
  clear() {
    memoryActiveTenantId = null;
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(ACTIVE_TENANT_ID_KEY);
    }
  },
};

export function redirectToLogin() {
  if (typeof window === "undefined" || window.location.pathname === "/login") return;
  const next = `${window.location.pathname}${window.location.search}`;
  const destination = new URL(
    `/login?next=${encodeURIComponent(next)}`,
    window.location.origin,
  );
  window.location.assign(destination);
}

export function redirectToPath(path: string) {
  if (typeof window === "undefined") return;
  window.location.href = path;
}
