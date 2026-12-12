import { Link, Outlet, useLocation } from "@tanstack/react-router";
import { Activity, Boxes, Radio, ShieldCheck, FlaskConical } from "lucide-react";

import { getToken } from "@/lib/api";
import { cn } from "@/lib/utils";

const NAV = [
  { to: "/" as const, label: "Mission Control", icon: Activity },
  { to: "/theatre" as const, label: "Agent Theatre", icon: Boxes },
  { to: "/approvals" as const, label: "Approvals", icon: ShieldCheck },
  { to: "/memory" as const, label: "Memory", icon: FlaskConical },
];

export function RootLayout() {
  const location = useLocation();
  const authed = Boolean(getToken());

  if (!authed && location.pathname !== "/login") {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="text-center">
          <p className="text-sm text-fg-muted">Sign in to continue.</p>
          <Link
            to="/login"
            className="mt-3 inline-block rounded-md bg-accent px-4 py-2 text-sm font-medium text-graphite-950"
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
      <aside className="flex w-56 flex-col border-r border-line bg-navy-950/60">
        <div className="flex items-center gap-2 px-4 py-4">
          <Radio className="h-5 w-5 text-accent" />
          <span className="font-semibold tracking-tight">imove</span>
        </div>
        <nav className="flex flex-col gap-1 px-2">
          {NAV.map(({ to, label, icon: Icon }) => (
            <Link
              key={label}
              to={to}
              className={cn(
                "flex items-center gap-2 rounded-md px-2 py-2 text-sm text-fg-muted hover:bg-graphite-800 hover:text-fg",
                location.pathname === to && "bg-graphite-800 text-fg",
              )}
            >
              <Icon className="h-4 w-4" />
              {label}
            </Link>
          ))}
        </nav>
      </aside>
      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  );
}
