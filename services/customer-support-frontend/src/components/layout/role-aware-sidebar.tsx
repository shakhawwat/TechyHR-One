"use client";

import React from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useTheme } from "next-themes";
import {
  Activity,
  ArrowLeft,
  ShoppingBag,
  Truck,
  Sliders,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  CheckCircle2,
  ChevronDown,
  Inbox,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  RefreshCw,
  Route,
  Radio,
  Search,
  ShieldCheck,
  Sun,
  Ticket,
  Timer,
  Users,
  X,
} from "lucide-react";

import { SupGentLogo } from "@/components/brand/supgent-logo";
import { cn } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import type { TenantMembershipOption, TenantRole } from "@/types/domain";

type NavItem = {
  href: string;
  label: string;
  icon: React.ElementType;
};

type NavGroup = {
  title?: string;
  items: NavItem[];
};

function roleLabel(role?: string | null) {
  switch (role) {
    case "administrator":
      return "Workspace Admin";
    case "supervisor":
      return "Support Lead";
    case "support_agent":
      return "Support Agent";
    default:
      return "Team Member";
  }
}

function membershipOptionLabel(option: TenantMembershipOption) {
  return `${option.tenant_slug} · ${roleLabel(option.role)}`;
}

function initials(name?: string | null) {
  if (!name) return "SG";
  return name
    .trim()
    .split(/\s+/)
    .map((part) => part[0])
    .filter(Boolean)
    .slice(0, 2)
    .join("")
    .toUpperCase();
}

function navGroupsForRole(role: TenantRole | string | null): NavGroup[] {
  if (role === "support_agent") {
    return [
      {
        title: "Work",
        items: [
          { href: "/dashboard/tickets", label: "Inbox", icon: Inbox },
          { href: "/dashboard/tickets?status=in_progress", label: "Live conversations", icon: Activity },
          { href: "/dashboard/tickets?status=waiting_for_customer", label: "Awaiting customer", icon: Timer },
          { href: "/dashboard/tickets?status=waiting_for_approval", label: "Awaiting approval", icon: CheckCircle2 },
          { href: "/dashboard/tickets?status=resolved", label: "Resolved", icon: Ticket },
        ],
      },
    ];
  }

  if (role === "supervisor") {
    return [
      {
        title: "Primary",
        items: [
          { href: "/dashboard", label: "Command Center", icon: LayoutDashboard },
          { href: "/dashboard/tickets", label: "Team Inbox", icon: Inbox },
          { href: "/dashboard/approvals", label: "Approvals", icon: CheckCircle2 },
          { href: "/dashboard/memory", label: "Knowledge", icon: BookOpen },
        ],
      },
      {
        title: "Operations",
        items: [
          { href: "/dashboard/workforce", label: "Workforce", icon: Users },
          { href: "/dashboard/sla", label: "Service Levels", icon: Timer },
          { href: "/dashboard/queues", label: "Queues / Routing", icon: Route },
        ],
      },
    ];
  }

  if (role === "administrator") {
    return [
      {
        title: "Customer Support",
        items: [
          { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
          { href: "/dashboard/tickets", label: "Unified Inbox", icon: Inbox },
          { href: "/dashboard/tickets?view=all", label: "Tickets", icon: Ticket },
          { href: "/dashboard/customers", label: "Customers", icon: Users },
          { href: "/dashboard/orders", label: "Orders", icon: ShoppingBag },
          { href: "/dashboard/stores", label: "Stores & Integrations", icon: Radio },
          { href: "/dashboard/delivery", label: "Delivery Management", icon: Truck },
        ],
      },
      {
        title: "Automation & AI",
        items: [
          { href: "/dashboard/agent-runs", label: "AI Agents", icon: Bot },
          { href: "/dashboard/automations", label: "Automation Builder", icon: Sliders },
          { href: "/dashboard/handoff", label: "Human Handover", icon: Route },
          { href: "/dashboard/memory", label: "Knowledge Base", icon: BookOpen },
          { href: "/dashboard/evaluations", label: "Analytics", icon: BarChart3 },
        ],
      },
      {
        title: "Administration",
        items: [
          { href: "/dashboard/employees", label: "Support Team", icon: Users },
          { href: "/dashboard/safety", label: "Settings", icon: ShieldCheck },
        ],
      },
    ];
  }

  return [];
}

function itemIsActive(pathname: string, searchParams: URLSearchParams, href: string) {
  const [itemPath, itemQuery = ""] = href.split("?");
  const itemParams = new URLSearchParams(itemQuery);
  const queryMatches = Array.from(itemParams.entries()).every(
    ([key, value]) => searchParams.get(key) === value,
  );

  if (href === "/dashboard") return pathname === "/dashboard";
  if (itemParams.size > 0) return pathname === itemPath && queryMatches;
  if (itemPath === "/dashboard/tickets") {
    return pathname === itemPath && searchParams.size === 0;
  }
  return pathname === itemPath || pathname.startsWith(`${itemPath}/`);
}

function sectionLabel(pathname: string, searchParams: URLSearchParams, role?: string | null) {
  if (pathname === "/dashboard") return "Command Center";
  if (pathname.startsWith("/dashboard/tickets/")) return "Conversation";
  if (pathname === "/dashboard/tickets") {
    if (searchParams.get("status") === "in_progress") return "Live conversations";
    if (searchParams.get("status") === "waiting_for_customer") return "Awaiting customer";
    if (searchParams.get("status") === "waiting_for_approval") return "Awaiting approval";
    if (searchParams.get("status") === "resolved") return "Resolved";
    return role === "support_agent" ? "Inbox" : "Team Inbox";
  }
  if (pathname.startsWith("/dashboard/approvals")) return "Approvals";
  if (pathname.startsWith("/dashboard/agent-runs")) return "AI Operations";
  if (pathname.startsWith("/dashboard/evaluations")) return "AI Quality";
  if (pathname.startsWith("/dashboard/employees")) return "Team / Workforce";
  if (pathname.startsWith("/dashboard/queues")) return "Queues / Routing";
  if (pathname.startsWith("/dashboard/channels")) return "Channels";
  if (pathname.startsWith("/dashboard/handoff")) return "Human Handoff";
  if (pathname.startsWith("/dashboard/safety")) return "AI Controls";
  if (pathname.startsWith("/dashboard/sla")) return "Service Levels";
  if (pathname.startsWith("/dashboard/workforce")) return "Workforce";
  if (pathname.startsWith("/dashboard/memory")) return "Knowledge";
  return "Workspace";
}

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { resolvedTheme, setTheme } = useTheme();
  const {
    user,
    role: tenantRole,
    tenant,
    tenantOptions,
    selectTenant,
    logout,
  } = useAuth();

  const activeRole = tenantRole || user?.role || "support_agent";
  const activeWorkspaceName = tenant?.slug ?? "Workspace";
  const navGroups = navGroupsForRole(activeRole);
  const showCommandRefresh = activeRole === "supervisor" && pathname === "/dashboard";

  return (
    <div className="flex min-h-full flex-col">
      <a
        href="/"
        className="mb-2 flex items-center gap-2 rounded-xl border border-[#16C2FF]/30 bg-[#16C2FF]/10 px-3 py-2 text-[12px] font-bold text-[#16C2FF] transition hover:bg-[#16C2FF]/20"
      >
        <ArrowLeft size={14} />
        Back to TechyHR One
      </a>

      <Link
        href={activeRole === "support_agent" ? "/dashboard/tickets" : "/dashboard"}
        onClick={onNavigate}
        className="interactive-nav flex h-14 items-center rounded-xl px-2 text-[#F7F5EC] hover:bg-white/6"
      >
        <SupGentLogo markClassName="h-8 w-8" />
      </Link>

      <div className="mt-3 rounded-2xl border border-white/10 bg-white/[0.045] p-3">
        <div className="text-[10px] font-bold uppercase tracking-[.14em] text-[#AEB2A3]">
          Workspace
        </div>
        {tenantOptions.length > 1 ? (
          <div className="mt-2">
            <label className="sr-only" htmlFor="sidebar-workspace">
              Active workspace
            </label>
            <div className="relative">
              <select
                id="sidebar-workspace"
                aria-label="Active workspace"
                value={tenant?.id ?? ""}
                onChange={(event) => selectTenant(event.target.value)}
                className="h-9 w-full appearance-none rounded-xl border border-white/10 bg-[#171A15] px-3 pr-8 text-[12px] font-bold text-[#F7F5EC] outline-none transition focus:border-[#8B5CF6]"
              >
                {!tenant?.id && <option value="">Choose workspace</option>}
                {tenantOptions.map((option) => (
                  <option key={option.tenant_id} value={option.tenant_id}>
                    {membershipOptionLabel(option)}
                  </option>
                ))}
              </select>
              <ChevronDown
                aria-hidden="true"
                size={14}
                className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[#AEB2A3]"
              />
            </div>
          </div>
        ) : (
          <div className="mt-2 flex items-center gap-2">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-[#8B5CF6]/15 text-[11px] font-black text-[#C4B5FD] shadow-[var(--shadow-xs)]">
              {activeWorkspaceName.slice(0, 1).toUpperCase()}
            </span>
            <div className="min-w-0">
              <div className="truncate text-[13px] font-black text-[#F7F5EC]">
                {activeWorkspaceName}
              </div>
              <div className="truncate text-[11px] font-semibold text-[#AEB2A3]">
                {roleLabel(activeRole)}
              </div>
            </div>
          </div>
        )}
      </div>

      <nav className="mt-5 space-y-5" aria-label="Primary sidebar navigation">
        {navGroups.map((group) => (
          <div key={group.title ?? "primary"}>
            {group.title ? (
              <div className="mb-1.5 px-2 text-[10px] font-bold uppercase tracking-[.13em] text-[#858B7B]">
                {group.title}
              </div>
            ) : null}
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const active = itemIsActive(pathname, searchParams, item.href);
                const Icon = item.icon;

                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={onNavigate}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "interactive-nav group flex h-9 items-center gap-2.5 rounded-xl px-2.5 text-[13px] font-semibold",
                      active
                        ? "bg-[#8B5CF6] text-white shadow-[0_10px_22px_rgba(109,40,217,0.25)] ring-1 ring-white/15"
                        : "text-[#C9CCBF] hover:bg-white/[0.07] hover:text-white",
                    )}
                  >
                    <Icon
                      size={16}
                      strokeWidth={1.9}
                      className={active ? "text-white" : "text-[#858B7B] group-hover:text-white"}
                    />
                    <span className="truncate">{item.label}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="mt-auto pt-5">
        <div className="mb-3 grid grid-cols-3 gap-2">
          <button
            type="button"
            aria-label="Search conversations"
            className="interactive-strong grid h-9 place-items-center rounded-xl border border-white/10 bg-white/[0.045] text-[#AEB2A3] hover:bg-white/[0.08] hover:text-white"
          >
            <Search size={15} />
          </button>
          <button
            type="button"
            aria-label="Notifications"
            className="interactive-strong grid h-9 place-items-center rounded-xl border border-white/10 bg-white/[0.045] text-[#AEB2A3] hover:bg-white/[0.08] hover:text-white"
          >
            <Bell size={15} />
          </button>
          <button
            type="button"
            aria-label={resolvedTheme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
            className="interactive-strong grid h-9 place-items-center rounded-xl border border-white/10 bg-white/[0.045] text-[#AEB2A3] hover:bg-white/[0.08] hover:text-white"
          >
            {resolvedTheme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
          </button>
        </div>

        {showCommandRefresh ? (
          <button
            type="button"
            onClick={() => globalThis.dispatchEvent(new Event("supgent:refresh-command-center"))}
            className="interactive-strong mb-3 flex h-9 w-full items-center justify-center gap-2 rounded-xl border border-white/10 bg-white/[0.045] text-[12px] font-bold text-[#C9CCBF] hover:bg-white/[0.08] hover:text-white"
          >
            <RefreshCw size={14} />
            Refresh
          </button>
        ) : null}

        <div className="rounded-2xl border border-white/10 bg-white/[0.045] p-2.5">
          <div className="flex items-center gap-2.5">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-[#8B5CF6]/15 text-[11px] font-black text-[#C4B5FD]">
              {initials(user?.full_name)}
            </span>
            <div className="min-w-0 flex-1">
              <div className="truncate text-[12px] font-black text-[#F7F5EC]">
                {user?.full_name || "SupGent User"}
              </div>
              <div className="truncate text-[11px] font-semibold text-[#AEB2A3]">
                {roleLabel(activeRole)}
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={logout}
            className="interactive-nav mt-2 flex h-8 w-full items-center justify-center gap-2 rounded-xl text-[12px] font-bold text-[#AEB2A3] hover:bg-white/[0.07] hover:text-white"
          >
            <LogOut size={14} />
            Sign out
          </button>
        </div>
      </div>
    </div>
  );
}

export function RoleAwareSidebar() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { role, user, tenant } = useAuth();
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const activeRole = role || user?.role || "support_agent";
  const section = sectionLabel(pathname, searchParams, activeRole);

  return (
    <>
      <div className="sticky top-0 z-40 border-b border-[#2E3328] bg-[#20231C]/95 px-4 py-2.5 backdrop-blur-xl lg:hidden">
        <div className="flex min-h-11 items-center gap-3">
          <Link
            href={activeRole === "support_agent" ? "/dashboard/tickets" : "/dashboard"}
            className="shrink-0"
          >
            <SupGentLogo compact markClassName="h-8 w-8" />
          </Link>
          <div className="min-w-0 flex-1">
            <div className="truncate text-[13px] font-black text-[#F7F5EC]">
              {section}
            </div>
            <div className="truncate text-[11px] font-semibold text-[#AEB2A3]">
              {tenant?.slug ?? roleLabel(activeRole)}
            </div>
          </div>
          <button
            type="button"
            aria-label="Open sidebar navigation"
            onClick={() => setMobileOpen(true)}
            className="grid h-10 w-10 place-items-center rounded-xl border border-white/10 bg-white/[0.06] text-[#F7F5EC]"
          >
            <Menu size={18} />
          </button>
        </div>
      </div>

      <aside className="fixed inset-y-0 left-0 z-40 hidden w-[240px] border-r border-[#2E3328] bg-[#20231C] px-3 py-3 text-[#F7F5EC] lg:block">
        <SidebarContent />
      </aside>

      {mobileOpen ? (
        <div
          className="fixed inset-0 z-50 bg-black/35 backdrop-blur-[2px] lg:hidden"
          onClick={() => setMobileOpen(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Sidebar navigation"
            className="h-full w-[min(19rem,88vw)] overflow-y-auto border-r border-[#2E3328] bg-[#20231C] p-3 shadow-[var(--shadow-md)]"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="mb-2 flex items-center justify-between">
              <SupGentLogo markClassName="h-8 w-8" />
              <button
                type="button"
                aria-label="Close sidebar navigation"
                onClick={() => setMobileOpen(false)}
                className="grid h-9 w-9 place-items-center rounded-xl border border-white/10 bg-white/[0.06] text-[#F7F5EC]"
              >
                <X size={17} />
              </button>
            </div>
            <SidebarContent onNavigate={() => setMobileOpen(false)} />
          </div>
        </div>
      ) : null}
    </>
  );
}
