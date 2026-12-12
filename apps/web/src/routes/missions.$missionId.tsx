import { useState, type ReactNode } from "react";
import { useParams } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ClipboardList,
  Cpu,
  FileText,
  History,
  Pause,
  Play,
  PlayCircle,
  ShieldCheck,
  Terminal,
} from "lucide-react";

import { api } from "@/lib/api";
import type { Mission } from "@/lib/types";
import { StatusBadge } from "@/components/ui/badge";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty";
import { StatusDot } from "@/components/ui/status";
import { TabPanel, Tabs, type Tab } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";

interface Task {
  id: string;
  title: string;
  description: string | null;
  required_specialization: string | null;
  status: string;
  order: number;
}
interface Assignment {
  id: string;
  agent_id: string;
  task_id: string | null;
  state: string;
  current_activity: string | null;
}
interface Execution {
  id: string;
  task_id: string | null;
  action_class: string;
  action_summary: string | null;
  status: string;
  tool: string | null;
  result: Record<string, unknown> | null;
  error: string | null;
}
interface Verification {
  id: string;
  execution_id: string | null;
  status: string;
  findings: Record<string, unknown> | null;
}
interface Evidence {
  id: string;
  kind: string;
  source: string | null;
  content: string | null;
  verification_status: string;
}
interface Artifact {
  id: string;
  kind: string;
  mime_type: string | null;
  size_bytes: number | null;
  sha256: string | null;
}
interface HistoryItem {
  seq: number;
  type: string;
  occurred_at: string;
  actor_type: string;
  actor_id: string | null;
  payload: Record<string, unknown>;
}

type TabId = "overview" | "plan" | "execution" | "evidence" | "history";

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-md border border-line bg-graphite-950 px-3 py-2">
      <div className="text-[9px] uppercase tracking-widest text-fg-dim">{label}</div>
      <div className="tabular mt-1 text-lg font-semibold">{value}</div>
    </div>
  );
}

/** Mission Workspace — the detailed source-of-truth view (document 10 §3C). */
export function MissionWorkspace() {
  const { missionId } = useParams({ from: "/missions/$missionId" });
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<TabId>("overview");

  const mission = useQuery({ queryKey: ["mission", missionId], queryFn: () => api.get<Mission>(`/api/v1/missions/${missionId}`) });
  const tasks = useQuery({ queryKey: ["mission", missionId, "tasks"], queryFn: () => api.get<Task[]>(`/api/v1/missions/${missionId}/tasks`) });
  const agents = useQuery({ queryKey: ["mission", missionId, "agents"], queryFn: () => api.get<Assignment[]>(`/api/v1/missions/${missionId}/agents`) });
  const executions = useQuery({ queryKey: ["mission", missionId, "executions"], queryFn: () => api.get<Execution[]>(`/api/v1/missions/${missionId}/executions`) });
  const verifications = useQuery({ queryKey: ["mission", missionId, "verifications"], queryFn: () => api.get<Verification[]>(`/api/v1/missions/${missionId}/verifications`) });
  const evidence = useQuery({ queryKey: ["mission", missionId, "evidence"], queryFn: () => api.get<Evidence[]>(`/api/v1/missions/${missionId}/evidence`) });
  const artifacts = useQuery({ queryKey: ["mission", missionId, "artifacts"], queryFn: () => api.get<Artifact[]>(`/api/v1/missions/${missionId}/artifacts`) });
  const history = useQuery({ queryKey: ["mission", missionId, "history"], queryFn: () => api.get<HistoryItem[]>(`/api/v1/missions/${missionId}/history`) });

  const action = useMutation({
    mutationFn: (op: "plan" | "start" | "pause" | "resume" | "cancel") =>
      api.post<Mission>(`/api/v1/missions/${missionId}/${op}`),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["mission", missionId] }),
  });

  if (mission.isLoading || !mission.data) {
    return <div className="p-6 text-sm text-fg-muted">Loading mission…</div>;
  }
  if (mission.isError) {
    return <div className="p-6 text-sm text-err">Mission not found.</div>;
  }

  const m = mission.data;
  const taskItems = tasks.data ?? [];
  const agentItems = agents.data ?? [];
  const execItems = executions.data ?? [];
  const verItems = verifications.data ?? [];
  const evItems = evidence.data ?? [];
  const artItems = artifacts.data ?? [];
  const historyItems = history.data ?? [];

  const tabs: Tab<TabId>[] = [
    { id: "overview", label: "Overview" },
    { id: "plan", label: "Plan & tasks", count: taskItems.length },
    { id: "execution", label: "Execution", count: execItems.length },
    { id: "evidence", label: "Evidence & artifacts", count: evItems.length + artItems.length },
    { id: "history", label: "History", count: historyItems.length },
  ];

  const canPlan = m.status === "DRAFT";
  const canStart = m.status === "READY";
  const canPause = ["EXECUTING", "VERIFYING", "READY"].includes(m.status);
  const canResume = m.status === "PAUSED";

  return (
    <div className="p-6">
      <header className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="truncate text-xl font-semibold tracking-tight">{m.title}</h1>
            <StatusBadge status={m.status} />
          </div>
          <p className="mt-1 max-w-2xl text-sm text-fg-muted">{m.raw_intention}</p>
          <div className="mono mt-1.5 text-[10px] text-fg-dim">{m.id}</div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {canPlan && (
            <ActionButton icon={<ClipboardList className="h-4 w-4" />} label="Plan" onClick={() => action.mutate("plan")} pending={action.isPending} />
          )}
          {canStart && (
            <ActionButton icon={<Play className="h-4 w-4" />} label="Start" onClick={() => action.mutate("start")} pending={action.isPending} primary />
          )}
          {canPause && (
            <ActionButton icon={<Pause className="h-4 w-4" />} label="Pause" onClick={() => action.mutate("pause")} pending={action.isPending} outline />
          )}
          {canResume && (
            <ActionButton icon={<PlayCircle className="h-4 w-4" />} label="Resume" onClick={() => action.mutate("resume")} pending={action.isPending} primary />
          )}
          {["EXECUTING", "BLOCKED", "VERIFYING", "READY", "PAUSED"].includes(m.status) && (
            <ActionButton icon={<span className="text-xs">×</span>} label="Cancel" onClick={() => action.mutate("cancel")} pending={action.isPending} danger />
          )}
          {action.isError && <span className="self-center text-xs text-err">{(action.error as Error).message}</span>}
        </div>
      </header>

      <Tabs tabs={tabs} active={tab} onChange={setTab} className="mb-5" />

      {tab === "overview" && (
        <TabPanel>
          <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-5">
            <Stat label="Status" value={m.status} />
            <Stat label="Tasks" value={`${taskItems.filter((t) => t.status === "done").length}/${taskItems.length}`} />
            <Stat label="Executions" value={execItems.length} />
            <Stat label="Verified" value={verItems.filter((v) => v.status === "passed").length} />
            <Stat label="Budget" value={m.budget_minor ?? "—"} />
          </div>
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader>Objective</CardHeader>
              <CardBody>
                <p className="text-sm leading-relaxed text-fg-muted">{m.objective ?? "Not yet interpreted."}</p>
                <div className="mt-4 border-t border-line pt-3">
                  <div className="text-[10px] uppercase tracking-widest text-fg-dim">Original intention</div>
                  <p className="mt-1 text-xs text-fg-dim">{m.raw_intention}</p>
                </div>
              </CardBody>
            </Card>
            <Card>
              <CardHeader action={<StatusDot state="ok" pulse={m.status === "EXECUTING"} />}>Mission health</CardHeader>
              <CardBody className="space-y-2">
                <HealthRow label="Plan" ok={taskItems.length > 0} detail={taskItems.length > 0 ? `${taskItems.length} tasks` : "no plan yet"} />
                <HealthRow label="Execution" ok={execItems.some((e) => e.status === "succeeded")} detail={`${execItems.filter((e) => e.status === "succeeded").length} succeeded`} />
                <HealthRow label="Verification" ok={verItems.some((v) => v.status === "passed")} detail={`${verItems.filter((v) => v.status === "passed").length} passed`} />
                <HealthRow label="Evidence" ok={evItems.length > 0} detail={`${evItems.length} items`} />
              </CardBody>
            </Card>
          </div>
        </TabPanel>
      )}

      {tab === "plan" && (
        <TabPanel>
          <Card>
            <CardHeader action={<span className="mono text-[10px] text-fg-dim">{taskItems.length} tasks</span>}>
              Task graph
            </CardHeader>
            {taskItems.length === 0 ? (
              <EmptyState icon={<ClipboardList className="h-6 w-6" />} title="No tasks planned" hint="Run Plan to decompose the objective." />
            ) : (
              <ol className="divide-y divide-line">
                {taskItems.map((t, i) => (
                  <li key={t.id} className="flex items-center gap-3 px-4 py-3">
                    <span className="mono flex h-6 w-6 shrink-0 items-center justify-center rounded border border-line text-[10px] text-fg-dim">
                      {String(i + 1).padStart(2, "0")}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="text-[13px] font-medium">{t.title}</div>
                      <div className="truncate text-[11px] text-fg-dim">{t.description}</div>
                    </div>
                    <span className="mono rounded bg-graphite-800 px-2 py-0.5 text-[10px] text-fg-muted">
                      {t.required_specialization ?? "—"}
                    </span>
                    <StatusBadge status={t.status} />
                  </li>
                ))}
              </ol>
            )}
          </Card>
        </TabPanel>
      )}

      {tab === "execution" && (
        <TabPanel>
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader action={<span className="mono text-[10px] text-fg-dim">{agentItems.length} assignments</span>}>
                Agents
              </CardHeader>
              {agentItems.length === 0 ? (
                <EmptyState icon={<Cpu className="h-6 w-6" />} title="No agents assigned" />
              ) : (
                <ul className="divide-y divide-line">
                  {agentItems.map((a) => (
                    <li key={a.id} className="flex items-center justify-between px-4 py-2.5">
                      <div className="mono truncate text-[11px]">{a.agent_id.slice(0, 8)}</div>
                      <span className="truncate text-[11px] text-fg-dim">{a.current_activity}</span>
                      <StatusBadge status={a.state} />
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card>
              <CardHeader action={<span className="mono text-[10px] text-fg-dim">{execItems.length} executions</span>}>
                Executions
              </CardHeader>
              {execItems.length === 0 ? (
                <EmptyState icon={<Terminal className="h-6 w-6" />} title="No executions yet" />
              ) : (
                <ul className="divide-y divide-line">
                  {execItems.map((e) => (
                    <li key={e.id} className="px-4 py-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-[12px]">{e.action_summary}</span>
                        <StatusBadge status={e.status} />
                      </div>
                      <div className="mono mt-1 text-[10px] text-fg-dim">
                        {e.tool} · {e.action_class}
                      </div>
                      {e.error && <div className="mt-1 text-[10px] text-err">{e.error}</div>}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
          <Card className="mt-5">
            <CardHeader action={<ShieldCheck className="h-3.5 w-3.5 text-ok" />}>Verifications</CardHeader>
            {verItems.length === 0 ? (
              <EmptyState title="No verification results yet" hint="Independent verification runs after execution." />
            ) : (
              <ul className="divide-y divide-line">
                {verItems.map((v) => (
                  <li key={v.id} className="flex items-center justify-between px-4 py-2.5">
                    <span className="mono text-[11px] text-fg-dim">{v.id.slice(0, 8)}</span>
                    <span className="truncate text-[11px] text-fg-muted">{JSON.stringify(v.findings).slice(0, 80)}</span>
                    <StatusBadge status={v.status} />
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </TabPanel>
      )}

      {tab === "evidence" && (
        <TabPanel>
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader>Evidence</CardHeader>
              {evItems.length === 0 ? (
                <EmptyState icon={<FileText className="h-6 w-6" />} title="No evidence collected" />
              ) : (
                <ul className="divide-y divide-line">
                  {evItems.map((e) => (
                    <li key={e.id} className="px-4 py-3">
                      <div className="flex items-center justify-between">
                        <span className="mono text-[10px] text-accent">{e.kind}</span>
                        <span className="text-[10px] text-fg-dim">{e.verification_status}</span>
                      </div>
                      <p className="mt-1 text-[12px] text-fg-muted">{e.content}</p>
                      {e.source && <div className="mono mt-1 truncate text-[10px] text-fg-dim">{e.source}</div>}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card>
              <CardHeader>Artifacts</CardHeader>
              {artItems.length === 0 ? (
                <EmptyState icon={<FileText className="h-6 w-6" />} title="No artifacts produced" />
              ) : (
                <ul className="divide-y divide-line">
                  {artItems.map((a) => (
                    <li key={a.id} className="flex items-center justify-between px-4 py-3">
                      <div>
                        <div className="text-[12px]">{a.kind}</div>
                        <div className="mono mt-0.5 text-[10px] text-fg-dim">
                          {a.mime_type} · {a.size_bytes ?? 0} B
                        </div>
                      </div>
                      <span className="mono text-[9px] text-fg-dim">{a.sha256?.slice(0, 12)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        </TabPanel>
      )}

      {tab === "history" && (
        <TabPanel>
          <Card>
            <CardHeader action={<span className="mono text-[10px] text-fg-dim">{historyItems.length} events</span>}>
              Durable event history
            </CardHeader>
            {historyItems.length === 0 ? (
              <EmptyState icon={<History className="h-6 w-6" />} title="No events yet" />
            ) : (
              <ul className="max-h-[600px] divide-y divide-line overflow-y-auto">
                {historyItems.map((h) => (
                  <li key={h.seq} className="flex items-start gap-3 px-4 py-2">
                    <span className="mono w-12 shrink-0 text-[10px] text-fg-dim">#{h.seq}</span>
                    <span className={cn("mono w-48 shrink-0 truncate text-[10px]", h.type.startsWith("verification") || h.type.startsWith("mission.completed") ? "text-ok" : h.type.startsWith("execution.failed") || h.type.startsWith("verification.rejected") ? "text-err" : "text-accent")}>
                      {h.type}
                    </span>
                    <span className="w-14 shrink-0 text-[10px] text-fg-dim">{h.actor_type}</span>
                    <span className="min-w-0 truncate text-[10px] text-fg-dim">
                      {JSON.stringify(h.payload).slice(0, 100)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </TabPanel>
      )}
    </div>
  );
}

function ActionButton({
  icon,
  label,
  onClick,
  pending,
  primary,
  outline,
  danger,
}: {
  icon: ReactNode;
  label: string;
  onClick: () => void;
  pending: boolean;
  primary?: boolean;
  outline?: boolean;
  danger?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      disabled={pending}
      className={cn(
        "inline-flex h-9 items-center gap-2 rounded-md px-3.5 text-[13px] font-medium transition-colors disabled:opacity-40",
        primary && "bg-accent text-graphite-950 hover:bg-accent-soft",
        outline && "border border-line text-fg-muted hover:border-graphite-500 hover:text-fg",
        danger && "border border-err/30 text-err hover:bg-err/10",
        !primary && !outline && !danger && "bg-graphite-800 text-fg hover:bg-graphite-700",
      )}
    >
      {icon}
      {label}
    </button>
  );
}

function HealthRow({ label, ok, detail }: { label: string; ok: boolean; detail: string }) {
  return (
    <div className="flex items-center justify-between rounded-md border border-line bg-graphite-950 px-3 py-2">
      <div className="flex items-center gap-2">
        <StatusDot state={ok ? "ok" : "warn"} />
        <span className="text-[12px]">{label}</span>
      </div>
      <span className="mono text-[10px] text-fg-dim">{detail}</span>
    </div>
  );
}
