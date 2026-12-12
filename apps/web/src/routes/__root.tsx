import { useEffect, useState } from "react";
import { Link, Outlet, useLocation } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Boxes,
  CircleDot,
  Cpu,
  FlaskConical,
  Monitor,
  Radio,
  ShieldCheck,
} from "lucide-react";

import { api, getToken } from "@/lib/api";
import { StatusDot } from "@/components/ui/status";
import { cn } from "@/lib/utils";

interface NavItem {
  to: "/" | "/theatre" | "/approvals" | "/memory" | "/desktop";
  label: string;
  icon: typeof Activity;
  match?: (path: string) => boolean;
}

const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: "OPERATE",
    items: [
      { to: "/", label: "Mission Control", icon: Activity },
      { to: "/theatre", label: "Agent Theatre", icon: Boxes },
      {
        to: "/approvals",
        label: "Approvals",
        icon: ShieldCheck,
        match: (p) => p.startsWith("/approvals"),
      },
      { to: "/desktop", label: "Desktop Control", icon: Monitor },
    ],
  },
  {
    label: "INTELLIGENCE",
    items: [
      {
        to: "/memory",
        label: "Memory",
        icon: FlaskConical,
        match: (p) => p.startsWith("/memory"),
      },
    ],
  },
];

function pageTitle(path: string): string {
  if (path === "/") return "Mission Control";
  if (path === "/theatre") return "Agent Theatre";
  if (path.startsWith("/approvals")) return "Approvals";
  if (path.startsWith("/memory")) return "Memory";
  if (path.startsWith("/desktop")) return "Desktop Control";
  if (path.startsWith("/missions/")) return "Mission Workspace";
  if (path === "/login") return "Sign in";
  return "imove";
}

export function RootLayout() {
  const location = useLocation();
  const authed = Boolean(getToken());
  const [clock, setClock] = useState(() => new Date());

  useEffect(() => {
    const id = setInterval(() => setClock(new Date()), 1000);
    return () => clearInterval(id);
  }, []);

  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api.get<{ status: string }>("/healthz"),
    refetchInterval: 15000,
    enabled: authed,
  });

  const approvals = useQuery({
    queryKey: ["approvals"],
    queryFn: () => api.get<{ items: { id: string; status: string }[] }>("/api/v1/approvals"),
    refetchInterval: 10000,
    enabled: authed,
  });

  const pendingCount = (approvals.data?.items ?? []).filter((a) => a.status === "pending").length;

  if (!authed && location.pathname !== "/login") {
    return (
      <div className="flex h-full items-center justify-center grid-bg">
        <div className="panel w-80 p-8 text-center">
          <Radio className="mx-auto mb-4 h-8 w-8 text-accent" />
          <p className="text-sm text-fg-muted">Sign in to continue.</p>
          <Link
            to="/login"
            className="mt-4 inline-block rounded-md bg-accent px-4 py-2 text-sm font-medium text-graphite-950 hover:bg-accent-soft"
          >
            Sign in
          </Link>
        </div>
      </div>
    );
  }

  if (location.pathname === "/login") {
    return <Outlet />;
  }

  return (
    <div className="flex h-full">
      {/* Sidebar */}
      <aside className="flex w-60 shrink-0 flex-col border-r border-line bg-navy-950">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <div className="flex h-7 w-7 items-center justify-center rounded-md border border-accent/40 bg-accent-dim">
            <Radio className="h-4 w-4 text-accent" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight">imove</div>
            <div className="mono text-[9px] uppercase tracking-widest text-fg-dim">
              intelligence core
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-6 px-3 py-2">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              <div className="px-2 pb-2 text-[10px] font-semibold uppercase tracking-widest text-fg-dim">
                {group.label}
              </div>
              <div className="space-y-0.5">
                {group.items.map(({ to, label, icon: Icon, match }) => {
                  const active = match ? match(location.pathname) : location.pathname === to;
                  return (
                    <Link
                      key={label}
                      to={to}
                      className={cn(
                        "group flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] transition-colors",
                        active
                          ? "bg-graphite-800 text-fg"
                          : "text-fg-muted hover:bg-graphite-850 hover:text-fg",
                      )}
                    >
                      <Icon className={cn("h-4 w-4", active ? "text-accent" : "text-fg-dim group-hover:text-fg-muted")} />
                      <span className="flex-1">{label}</span>
                      {label === "Approvals" && pendingCount > 0 && (
                        <span className="mono rounded bg-warn/15 px-1.5 py-0.5 text-[10px] text-warn">
                          {pendingCount}
                        </span>
                      )}
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-line px-5 py-4">
          <div className="flex items-center gap-2">
            <StatusDot state={health.data?.status === "ok" ? "ok" : "error"} pulse={health.data?.status === "ok"} />
            <span className="mono text-[10px] uppercase tracking-wide text-fg-dim">
              {health.isError ? "disconnected" : health.data?.status === "ok" ? "system online" : "connecting"}
            </span>
          </div>
          <div className="mt-2 flex items-center gap-2 text-[11px] text-fg-dim">
            <Cpu className="h-3 w-3" />
            <span className="mono">modular monolith · v0.1</span>
          </div>
        </div>
      </aside>

      {/* Main */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center justify-between border-b border-line bg-graphite-950/80 px-6 backdrop-blur">
          <div className="flex items-center gap-2 text-[13px]">
            <CircleDot className="h-3.5 w-3.5 text-accent" />
            <span className="text-fg-dim">imove</span>
            <span className="text-fg-dim">/</span>
            <span className="font-medium text-fg">{pageTitle(location.pathname)}</span>
          </div>
          <div className="flex items-center gap-4">
            {pendingCount > 0 && (
              <Link
                to="/approvals"
                className="mono flex items-center gap-1.5 rounded border border-warn/30 bg-warn/10 px-2 py-1 text-[10px] text-warn hover:bg-warn/20"
              >
                <ShieldCheck className="h-3 w-3" />
                {pendingCount} pending
              </Link>
            )}
            <span className="mono text-[11px] tabular text-fg-dim">
              {clock.toISOString().slice(11, 19)} UTC
            </span>
          </div>
        </header>

        <main className="min-h-0 flex-1 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
