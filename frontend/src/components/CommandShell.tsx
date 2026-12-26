"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Globe2,
  Home,
  LayoutDashboard,
  LogOut,
  Menu,
  Radio,
  Search,
  Shield,
  ShieldAlert,
  Truck,
  X,
} from "lucide-react";
import { useAuth } from "./AuthContext";
import { apiFetch } from "@/lib/api";
import type { NotificationItem } from "@/lib/types";
import { cn, formatRelative } from "@/lib/utils";
import { DemoTag } from "./ui/Badges";

interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  roles: string[];
}

const NAV_ITEMS: NavItem[] = [
  { label: "Command Overview", href: "/command", icon: LayoutDashboard, roles: ["admin"] },
  { label: "Incident Queue", href: "/command/incidents", icon: AlertTriangle, roles: ["admin"] },
  { label: "Geospatial Map", href: "/command/map", icon: Globe2, roles: ["admin", "rescue_member", "shelter_manager"] },
  { label: "Rescue Teams", href: "/command/teams", icon: Truck, roles: ["admin"] },
  { label: "Field Operations", href: "/rescue", icon: Radio, roles: ["admin", "rescue_member"] },
  { label: "Shelters & Relief", href: "/command/shelters", icon: Home, roles: ["admin", "shelter_manager"] },
  { label: "Analytics & Export", href: "/command/analytics", icon: BarChart3, roles: ["admin", "shelter_manager"] },
  { label: "Audit & Adapters", href: "/command/audit", icon: ClipboardList, roles: ["admin"] },
];

export function CommandShell({
  title,
  subtitle,
  breadcrumbs,
  actions,
  compactHeader = false,
  allowedRoles = ["admin", "rescue_member", "shelter_manager"],
  children,
}: {
  title: string;
  subtitle?: string;
  breadcrumbs?: { label: string; href?: string }[];
  actions?: React.ReactNode;
  compactHeader?: boolean;
  allowedRoles?: string[];
  children: React.ReactNode;
}) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unread, setUnread] = useState(0);
  const [searchQuery, setSearchQuery] = useState("");

  const fetchNotifications = useCallback(async () => {
    if (!user) return;
    try {
      const res = await apiFetch<{ notifications: NotificationItem[]; unread_count: number }>("/notifications");
      setNotifications(res.notifications);
      setUnread(res.unread_count);
    } catch {
      // silent background polling
    }
  }, [user]);

  useEffect(() => {
    if (!loading && !user) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [loading, user, router, pathname]);

  useEffect(() => {
    fetchNotifications();
    const timer = setInterval(fetchNotifications, 25000);
    return () => clearInterval(timer);
  }, [fetchNotifications]);

  const markAllRead = async () => {
    await apiFetch("/notifications/read-all", { method: "POST" });
    fetchNotifications();
  };

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    router.push(`/command/incidents?search=${encodeURIComponent(searchQuery.trim())}`);
  };

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-ops-bg text-xs text-ops-muted">
        <span className="mr-2.5 h-4 w-4 animate-spin rounded-full border-2 border-ops-borderStrong border-t-blue-500" />
        Verifying session credentials...
      </div>
    );
  }

  if (!allowedRoles.includes(user.role)) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-ops-bg px-6 text-center">
        <ShieldAlert className="mb-3 h-10 w-10 text-red-400" />
        <h1 className="text-lg font-semibold">Access Restricted</h1>
        <p className="mt-1 max-w-md text-xs text-ops-muted">
          Your role (<span className="font-mono text-ops-text">{user.role}</span>) does not have permission to view this operational console.
        </p>
        <div className="mt-5 flex gap-3">
          <Link
            href={user.role === "rescue_member" ? "/rescue" : user.role === "shelter_manager" ? "/command/shelters" : "/"}
            className="ops-btn-primary"
          >
            Go to Your Portal
          </Link>
          <button onClick={() => { logout(); router.push("/login"); }} className="ops-btn-secondary">
            Switch Account
          </button>
        </div>
      </div>
    );
  }

  const visibleNav = NAV_ITEMS.filter((item) => item.roles.includes(user.role));

  return (
    <div className="flex min-h-screen bg-ops-bg text-ops-text">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "hidden md:flex flex-col border-r border-ops-border bg-ops-panel transition-[width] duration-150 shrink-0",
          collapsed ? "w-14" : "w-56"
        )}
      >
        <div className="flex h-12 items-center justify-between border-b border-ops-border px-3">
          <Link href="/" className="flex items-center gap-2 overflow-hidden">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-blue-600/20 border border-blue-500/40 text-blue-400">
              <Shield className="h-3.5 w-3.5" />
            </div>
            {!collapsed && (
              <div className="leading-none">
                <div className="text-sm font-bold tracking-tight text-white">CrisisGrid</div>
                <div className="mt-0.5 text-[9px] font-mono uppercase tracking-wider text-ops-dim">Ops Console</div>
              </div>
            )}
          </Link>
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="rounded p-1 text-ops-dim hover:bg-ops-surface hover:text-ops-text"
            aria-label="Toggle sidebar"
          >
            {collapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronLeft className="h-3.5 w-3.5" />}
          </button>
        </div>

        <nav className="flex-1 space-y-0.5 p-2 overflow-y-auto">
          {visibleNav.map((item) => {
            const active = item.href === "/command" ? pathname === "/command" : pathname.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                title={collapsed ? item.label : undefined}
                className={cn(
                  "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[12.5px] font-medium transition",
                  active
                    ? "bg-blue-600/15 text-blue-400 border border-blue-500/35"
                    : "text-ops-muted border border-transparent hover:bg-ops-surface hover:text-ops-text"
                )}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-ops-border p-2.5 space-y-2">
          {!collapsed && (
            <div className="rounded-md bg-ops-surface/80 border border-ops-border px-2.5 py-2 text-[10.5px] text-ops-muted leading-snug">
              <div className="flex items-center gap-1.5 font-semibold text-amber-300 mb-0.5">
                <Activity className="h-3 w-3" /> Decision Support
              </div>
              AI outputs are advisory. Human approval required for dispatches.
            </div>
          )}
          <Link href="/report" className="ops-btn-secondary w-full text-[11px] py-1.5" title="Open Public Citizen Portal">
            {collapsed ? "!" : "Public Report Portal"}
          </Link>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="fixed inset-0 bg-black/75" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 flex w-64 flex-col bg-ops-panel border-r border-ops-border">
            <div className="flex h-12 items-center justify-between border-b border-ops-border px-4">
              <span className="text-sm font-bold text-white">CrisisGrid Ops</span>
              <button onClick={() => setMobileOpen(false)} className="p-1 text-ops-muted" aria-label="Close navigation">
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="flex-1 space-y-1 p-3 overflow-y-auto">
              {visibleNav.map((item) => {
                const Icon = item.icon;
                const active = item.href === "/command" ? pathname === "/command" : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={cn(
                      "flex items-center gap-2.5 rounded-md px-3 py-2.5 text-sm font-medium",
                      active ? "bg-blue-600/15 text-blue-400 border border-blue-500/35" : "text-ops-muted hover:bg-ops-surface"
                    )}
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
            <div className="border-t border-ops-border p-3">
              <Link href="/report" onClick={() => setMobileOpen(false)} className="ops-btn-secondary w-full py-2.5 text-xs">
                Public Report Portal
              </Link>
            </div>
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-30 flex h-12 items-center justify-between gap-2.5 border-b border-ops-border bg-ops-panel/95 px-3 sm:px-5 backdrop-blur">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="md:hidden rounded-md border border-ops-border bg-ops-surface p-1.5 text-ops-muted hover:text-white"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            {user.role === "admin" && (
              <form onSubmit={handleSearch} className="relative hidden sm:block w-56 lg:w-72">
                <Search className="pointer-events-none absolute left-2.5 top-1.5 h-3.5 w-3.5 text-ops-dim" />
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search ID, location, incident..."
                  className="w-full rounded-md border border-ops-borderStrong bg-ops-surface py-1 pl-8 pr-2.5 text-xs text-ops-text placeholder:text-ops-dim focus:border-blue-500 focus:outline-none"
                />
              </form>
            )}
            <DemoTag label="ASSAM FLOOD EXERCISE • DEMO" className="hidden lg:inline-flex" />
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {/* Notification Bell */}
            <div className="relative">
              <button
                onClick={() => setNotifOpen((o) => !o)}
                className="relative rounded-md border border-ops-borderStrong bg-ops-surface p-1.5 text-ops-muted hover:text-ops-text transition"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unread > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white tabular-nums">
                    {unread > 9 ? "9+" : unread}
                  </span>
                )}
              </button>
              {notifOpen && (
                <>
                  <div className="fixed inset-0 z-40" onClick={() => setNotifOpen(false)} />
                  <div className="absolute right-0 mt-2 w-80 max-w-[calc(100vw-24px)] rounded-lg border border-ops-borderStrong bg-ops-panel shadow-2xl z-50">
                    <div className="flex items-center justify-between border-b border-ops-border px-3 py-2">
                      <span className="text-xs font-semibold">Alerts &amp; Notifications</span>
                      <button onClick={markAllRead} className="text-[11px] text-blue-400 hover:underline">
                        Mark all read
                      </button>
                    </div>
                    <div className="max-h-72 overflow-y-auto divide-y divide-ops-border">
                      {notifications.length === 0 ? (
                        <div className="px-3 py-6 text-center text-xs text-ops-dim">No notifications</div>
                      ) : (
                        notifications.map((n) => (
                          <Link
                            key={n.id}
                            href={n.link_path || "#"}
                            onClick={() => setNotifOpen(false)}
                            className={cn("block px-3 py-2.5 hover:bg-ops-surface transition", !n.is_read && "bg-blue-500/5")}
                          >
                            <div className="flex items-start justify-between gap-2">
                              <span
                                className={cn(
                                  "text-xs font-medium",
                                  n.severity === "critical" ? "text-red-400" : n.severity === "warning" ? "text-amber-300" : "text-ops-text"
                                )}
                              >
                                {n.title}
                              </span>
                              <span className="shrink-0 text-[10px] text-ops-dim">{formatRelative(n.created_at)}</span>
                            </div>
                            <p className="mt-0.5 text-[11px] text-ops-muted line-clamp-2">{n.message}</p>
                          </Link>
                        ))
                      )}
                    </div>
                  </div>
                </>
              )}
            </div>

            {/* User Profile & Sign Out (generous width so full name does not truncate) */}
            <div className="flex items-center gap-2 rounded-md border border-ops-borderStrong bg-ops-surface px-2.5 py-1">
              <div className="hidden sm:block text-right leading-tight">
                <div className="text-xs font-medium text-ops-text whitespace-nowrap max-w-[230px] truncate">
                  {user.full_name}
                </div>
                <div className="text-[9.5px] font-mono uppercase text-blue-400 whitespace-nowrap">
                  {user.role.replace("_", " ")}
                </div>
              </div>
              <button
                onClick={() => {
                  logout();
                  router.push("/login");
                }}
                title="Sign out"
                aria-label="Sign out"
                className="rounded p-1 text-ops-dim hover:bg-ops-elevated hover:text-red-400 transition"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </header>

        {/* Page Header */}
        <div
          className={cn(
            "border-b border-ops-border bg-ops-bg px-3.5 sm:px-5",
            compactHeader ? "py-2" : "py-3"
          )}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0">
              {breadcrumbs && breadcrumbs.length > 0 && !compactHeader && (
                <div className="mb-0.5 flex items-center gap-1.5 text-[10.5px] text-ops-dim">
                  {breadcrumbs.map((bc, idx) => (
                    <React.Fragment key={bc.label}>
                      {idx > 0 && <span>/</span>}
                      {bc.href ? (
                        <Link href={bc.href} className="hover:text-ops-muted">{bc.label}</Link>
                      ) : (
                        <span className="text-ops-muted">{bc.label}</span>
                      )}
                    </React.Fragment>
                  ))}
                </div>
              )}
              <h1 className={cn("font-semibold tracking-tight text-white", compactHeader ? "text-base" : "text-lg")}>
                {title}
              </h1>
              {subtitle && !compactHeader && (
                <p className="mt-0.5 text-xs text-ops-muted">{subtitle}</p>
              )}
            </div>
            {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
          </div>
        </div>

        {/* Main Workspace */}
        <main className={cn("flex-1 min-w-0", compactHeader ? "p-3 sm:p-4" : "p-3.5 sm:p-5")}>
          {children}
        </main>
      </div>
    </div>
  );
}
