import { createRootRoute, createRoute, createRouter } from "@tanstack/react-router";

import { RootLayout } from "./routes/__root";
import { MissionControl } from "./routes/index";
import { Login } from "./routes/login";
import { MissionWorkspace } from "./routes/missions.$missionId";
import { AgentTheatre } from "./routes/theatre";
import { Approvals } from "./routes/approvals";
import { Memory } from "./routes/memory";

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
  component: AgentTheatre,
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

const routeTree = rootRoute.addChildren([
  indexRoute,
  loginRoute,
  missionRoute,
  theatreRoute,
  approvalsRoute,
  memoryRoute,
]);

export const router = createRouter({ routeTree });

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
