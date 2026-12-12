import { lazy, Suspense } from "react";
import { createRootRoute, createRoute, createRouter } from "@tanstack/react-router";

import { RootLayout } from "./routes/__root";
import { MissionControl } from "./routes/index";
import { Login } from "./routes/login";
import { MissionWorkspace } from "./routes/missions.$missionId";
import { Approvals } from "./routes/approvals";
import { Memory } from "./routes/memory";
import { DesktopControl } from "./routes/desktop";

// React Flow is heavy — load the Agent Theatre only when visited.
const AgentTheatre = lazy(() =>
  import("./routes/theatre").then((m) => ({ default: m.AgentTheatre })),
);

const rootRoute = createRootRoute({
  component: RootLayout,
});

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  component: MissionControl,
});

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  component: Login,
});

const missionRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/missions/$missionId",
  component: MissionWorkspace,
});

const theatreRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/theatre",
  component: () => (
    <Suspense fallback={<div className="p-6 text-sm text-fg-muted">Loading Agent Theatre…</div>}>
      <AgentTheatre />
    </Suspense>
  ),
});

const approvalsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/approvals",
  component: Approvals,
});

const memoryRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/memory",
  component: Memory,
});

const desktopRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/desktop",
  component: DesktopControl,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  loginRoute,
  missionRoute,
  theatreRoute,
  approvalsRoute,
  memoryRoute,
  desktopRoute,
]);

export const router = createRouter({ routeTree });

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
