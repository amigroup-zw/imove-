import { useEffect, useRef, useState } from "react";
import { Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Plus,
  Radio,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";

import { api } from "@/lib/api";
import { openStream } from "@/lib/sse";
import type { EventEnvelope, Mission, MissionList } from "@/lib/types";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty";
import { StatusDot } from "@/components/ui/status";
import { cn } from "@/lib/utils";

interface Agent {
  id: string;
  name: string;
  specialization: string;
  status: string;
}

interface Approval {
  id: string;
  mission_id: string;
  action_class: string;
  status: string;
}

const EVENT_TONE: Record<string, "ok" | "warn" | "err" | "info" | "violet" | "accent"> = {
  "verification.passed": "ok",
  "mission.completed": "ok",
  "execution.completed": "ok",
  "verification.rejected": "err",
  "execution.failed": "err",
  "mission.blocked": "err",
  "approval.requested": "warn",
  "execution.authorization.requested": "warn",
  "agent.objection.raised": "violet",
  "agent.proposal.submitted": "violet",
  "agent.proposal.revised": "violet",
  "agent.evaluation.completed": "violet",
  "execution.started": "accent",
  "agent.assigned": "info",
};

const TONE_CLASS: Record<string, string> = {
  ok: "text-ok",
  warn: "text-warn",
  err: "text-err",
  info: "text-info",
  violet: "text-violet",
  accent: "text-accent",
};

function Kpi({
  label,
  value,
  icon: Icon,
  tone,
  to,
}: {
  label: string;
  value: number | string;
  icon: typeof Activity;
  tone: "accent" | "warn" | "ok" | "info";
  to?: "/" | "/approvals";
}) {
  const color = {
    accent: "text-accent",
    warn: "text-warn",
    ok: "text-ok",
    info: "text-info",
  }[tone];
  const inner = (
    <Card className={cn("p-4 transition-colors", to && "hover:bg-graphite-850")}>
      <div className="flex items-center justify-between">
        <span className="text-[10px] font-semibold uppercase tracking-widest text-fg-dim">{label}</span>
        <Icon className={cn("h-4 w-4", color)} />
      </div>
      <div className={cn("tabular mt-2 text-2xl font-semibold", color)}>{value}</div>
    </Card>
  );
  return to ? <Link to={to}>{inner}</Link> : inner;
}

/** Mission Control — operational overview (document 10 §3A). */
export function MissionControl() {
  const queryClient = useQueryClient();
  const [intention, setIntention] = useState("");
  const [events, setEvents] = useState<EventEnvelope[]>([]);
  const streamRef = useRef<ReturnType<typeof openStream> | null>(null);

  const missions = useQuery({
    queryKey: ["missions"],
    queryFn: () => api.get<MissionList>("/api/v1/missions"),
  });
  const agents = useQuery({
    queryKey: ["agents"],
    queryFn: () => api.get<Agent[]>("/api/v1/agents"),
  });
  const approvals = useQuery({
    queryKey: ["approvals"],
    queryFn: () => api.get<{ items: Approval[] }>("/api/v1/approvals"),
  });

  useEffect(() => {
    streamRef.current = openStream("/api/v1/stream", {
      onEvent: (event) => {
        setEvents((prev) => [event, ...prev].slice(0, 60));
        if (event.type.startsWith("mission.") || event.type.startsWith("approval.")) {
          void queryClient.invalidateQueries({ queryKey: ["missions"] });
          void queryClient.invalidateQueries({ queryKey: ["approvals"] });
        }
      },
    });
    return () => streamRef.current?.close();
  }, [queryClient]);

  const create = useMutation({
    mutationFn: () => api.post<Mission>("/api/v1/missions", { intention }),
    onSuccess: () => {
      setIntention("");
      void queryClient.invalidateQueries({ queryKey: ["missions"] });
    },
  });

  const items = missions.data?.items ?? [];
  const pendingApprovals = (approvals.data?.items ?? []).filter((a) => a.status === "pending");
  const recentlyVerified = events.filter((e) => e.type === "verification.passed").slice(0, 3);

  return (
    <div className="p-6">
      <header className="mb-6 flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Mission Control</h1>
          <p className="mt-1 text-sm text-fg-muted">Operational overview of the intelligence core.</p>
        </div>
        <div className="flex items-center gap-2 mono text-[10px] uppercase tracking-wide text-fg-dim">
          <StatusDot state="ok" pulse={events.length > 0} />
          {events.length > 0 ? "streaming" : "awaiting events"}
        </div>
      </header>

      {/* KPIs */}
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="Active missions" value={items.length} icon={Activity} tone="accent" />
        <Kpi label="Pending approvals" value={pendingApprovals.length} icon={ShieldAlert} tone="warn" to="/approvals" />
        <Kpi label="Registered agents" value={agents.data?.length ?? 0} icon={Radio} tone="info" />
        <Kpi label="Verified this session" value={recentlyVerified.length} icon={CheckCircle2} tone="ok" />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* Left: composer + missions */}
        <div className="space-y-6 xl:col-span-2">
          <Card>
            <CardHeader>New intention</CardHeader>
            <CardBody>
              <textarea
                className="mb-3 w-full resize-none rounded-md border border-line bg-graphite-950 px-3 py-2 text-sm placeholder:text-fg-dim focus:border-accent/50 focus:outline-none"
                rows={3}
                placeholder="Research and summarise the current state of…"
                value={intention}
                onChange={(e) => setIntention(e.target.value)}
              />
              <div className="flex items-center justify-between">
                <span className="text-[11px] text-fg-dim">
                  Intentions become missions, plans, tasks and verified outcomes.
                </span>
                <button
                  onClick={() => create.mutate()}
                  disabled={!intention.trim() || create.isPending}
                  className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-4 text-sm font-medium text-graphite-950 transition-colors hover:bg-accent-soft disabled:opacity-40"
                >
                  <Plus className="h-4 w-4" />
                  {create.isPending ? "Creating…" : "Create mission"}
                </button>
              </div>
              {create.isError && <p className="mt-2 text-xs text-err">{(create.error as Error).message}</p>}
            </CardBody>
          </Card>

          <Card>
            <CardHeader action={<span className="mono text-[10px] text-fg-dim">{items.length} total</span>}>
              Missions
            </CardHeader>
            {items.length === 0 ? (
              <EmptyState
                icon={<Activity className="h-6 w-6" />}
                title={missions.isLoading ? "Loading…" : "No missions yet"}
                hint="Capture an intention above to create the first one."
              />
            ) : (
              <ul className="divide-y divide-line">
                {items.map((m) => (
                  <li key={m.id}>
                    <Link
                      to="/missions/$missionId"
                      params={{ missionId: m.id }}
                      className="group flex items-center gap-4 px-4 py-3 transition-colors hover:bg-graphite-850"
                    >
                      <StatusDot state={m.status === "COMPLETED" ? "COMPLETED" : m.status === "BLOCKED" ? "BLOCKED" : "EXECUTING"} />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[13px] font-medium">{m.title}</div>
                        <div className="mono mt-0.5 truncate text-[10px] text-fg-dim">{m.raw_intention}</div>
                      </div>
                      <StatusBadge status={m.status} />
                      <ArrowRight className="h-3.5 w-3.5 text-fg-dim transition-transform group-hover:translate-x-0.5 group-hover:text-accent" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        {/* Right: approvals + events */}
        <div className="space-y-6">
          <Card>
            <CardHeader action={<Badge tone="warn">ACTION REQUIRED</Badge>}>
              Pending approvals
            </CardHeader>
            {pendingApprovals.length === 0 ? (
              <div className="px-4 py-8 text-center text-xs text-fg-dim">Nothing awaiting your decision.</div>
            ) : (
              <ul className="divide-y divide-line">
                {pendingApprovals.slice(0, 5).map((a) => (
                  <li key={a.id} className="flex items-center justify-between px-4 py-2.5">
                    <div>
                      <Badge tone="warn" className="mono">{a.action_class}</Badge>
                      <div className="mono mt-1 text-[10px] text-fg-dim">{a.id.slice(0, 8)}</div>
                    </div>
                    <Link
                      to="/approvals"
                      className="rounded border border-line px-2 py-1 text-[10px] text-fg-muted hover:border-accent/40 hover:text-accent"
                    >
                      Review
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card>
            <CardHeader
              action={
                <span className="flex items-center gap-1.5 mono text-[10px] text-fg-dim">
                  <ShieldCheck className="h-3 w-3 text-ok" /> verified
                </span>
              }
            >
              Recently verified
            </CardHeader>
            {recentlyVerified.length === 0 ? (
              <div className="px-4 py-6 text-center text-xs text-fg-dim">No verified outcomes yet.</div>
            ) : (
              <ul className="divide-y divide-line">
                {recentlyVerified.map((e) => (
                  <li key={`${e.seq}-${e.id}`} className="px-4 py-2">
                    <div className="mono text-[11px] text-ok">{e.type}</div>
                    <div className="mono mt-0.5 text-[10px] text-fg-dim">seq #{e.seq}</div>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card>
            <CardHeader action={<span className="mono text-[10px] text-fg-dim">LIVE</span>}>
              Event stream
            </CardHeader>
            <ul className="max-h-72 divide-y divide-line overflow-y-auto">
              {events.length === 0 ? (
                <li className="px-4 py-10 text-center text-xs text-fg-dim">Waiting for backend events…</li>
              ) : (
                events.map((e) => (
                  <li key={`${e.seq}-${e.id}`} className="px-4 py-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className={cn("mono truncate text-[10px]", TONE_CLASS[EVENT_TONE[e.type] ?? "accent"])}>
                        {e.type}
                      </span>
                      <span className="mono shrink-0 text-[9px] text-fg-dim">#{e.seq}</span>
                    </div>
                    <div className="mt-0.5 text-[10px] text-fg-dim">
                      {e.actor.type}{e.actor.id ? ` · ${e.actor.id.slice(0, 8)}` : ""}
                    </div>
                  </li>
                ))
              )}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}
