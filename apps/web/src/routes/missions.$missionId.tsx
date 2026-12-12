import { useParams } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, Pause, ListTodo, PlayCircle } from "lucide-react";

import { api } from "@/lib/api";
import type { Mission } from "@/lib/types";
import { Button } from "@/components/ui/button";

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
  started_at: string | null;
  finished_at: string | null;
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

interface HistoryItem {
  seq: number;
  type: string;
  occurred_at: string;
  actor_type: string;
  aggregate_type: string;
  payload: Record<string, unknown>;
}

function StatusBadge({ status }: { status: string }) {
  const tone =
    status === "COMPLETED" || status === "done" || status === "passed" || status === "succeeded"
      ? "text-ok border-ok/30 bg-ok/10"
      : status === "BLOCKED" || status === "FAILED" || status === "failed" || status === "rejected"
        ? "text-err border-err/30 bg-err/10"
        : "text-fg-muted border-line";
  return (
    <span className={`rounded-full border px-2 py-0.5 text-xs ${tone}`}>{status}</span>
  );
}

/** Mission Workspace — the detailed, source-of-truth view (document 10 §3C). */
export function MissionWorkspace() {
  const { missionId } = useParams({ from: "/missions/$missionId" });
  const queryClient = useQueryClient();

  const mission = useQuery({
    queryKey: ["mission", missionId],
    queryFn: () => api.get<Mission>(`/api/v1/missions/${missionId}`),
  });
  const tasks = useQuery({
    queryKey: ["mission", missionId, "tasks"],
    queryFn: () => api.get<Task[]>(`/api/v1/missions/${missionId}/tasks`),
  });
  const agents = useQuery({
    queryKey: ["mission", missionId, "agents"],
    queryFn: () => api.get<Assignment[]>(`/api/v1/missions/${missionId}/agents`),
  });
  const executions = useQuery({
    queryKey: ["mission", missionId, "executions"],
    queryFn: () => api.get<Execution[]>(`/api/v1/missions/${missionId}/executions`),
  });
  const verifications = useQuery({
    queryKey: ["mission", missionId, "verifications"],
    queryFn: () => api.get<Verification[]>(`/api/v1/missions/${missionId}/verifications`),
  });
  const evidence = useQuery({
    queryKey: ["mission", missionId, "evidence"],
    queryFn: () => api.get<Evidence[]>(`/api/v1/missions/${missionId}/evidence`),
  });
  const history = useQuery({
    queryKey: ["mission", missionId, "history"],
    queryFn: () => api.get<HistoryItem[]>(`/api/v1/missions/${missionId}/history`),
  });

  const action = useMutation({
    mutationFn: (op: "plan" | "start" | "pause" | "resume" | "cancel") =>
      api.post<Mission>(`/api/v1/missions/${missionId}/${op}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["mission", missionId] });
    },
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
  const historyItems = history.data ?? [];

  const canPlan = m.status === "DRAFT";
  const canStart = m.status === "READY";
  const canPause = ["EXECUTING", "VERIFYING", "READY"].includes(m.status);
  const canResume = m.status === "PAUSED";

  return (
    <div className="p-6">
      <header className="mb-6 flex items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex items-center gap-3">
            <h1 className="truncate text-xl font-semibold tracking-tight">{m.title}</h1>
            <StatusBadge status={m.status} />
          </div>
          <p className="mt-1 text-sm text-fg-muted">{m.raw_intention}</p>
        </div>
        <div className="flex shrink-0 gap-2">
          {canPlan && (
            <Button size="sm" onClick={() => action.mutate("plan")} disabled={action.isPending}>
              <ListTodo className="h-4 w-4" /> Plan
            </Button>
          )}
          {canStart && (
            <Button size="sm" onClick={() => action.mutate("start")} disabled={action.isPending}>
              <Play className="h-4 w-4" /> Start
            </Button>
          )}
          {canPause && (
            <Button size="sm" variant="outline" onClick={() => action.mutate("pause")}>
              <Pause className="h-4 w-4" /> Pause
            </Button>
          )}
          {canResume && (
            <Button size="sm" onClick={() => action.mutate("resume")}>
              <PlayCircle className="h-4 w-4" /> Resume
            </Button>
          )}
          {action.isError && (
            <span className="self-center text-xs text-err">{(action.error as Error).message}</span>
          )}
        </div>
      </header>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-lg border border-line bg-graphite-900 p-4">
          <h2 className="mb-2 text-sm font-medium">Objective</h2>
          <p className="text-sm text-fg-muted">{m.objective ?? "Not yet interpreted."}</p>
        </section>

        <section className="rounded-lg border border-line bg-graphite-900 p-4">
          <h2 className="mb-2 text-sm font-medium">Plan &amp; tasks</h2>
          {taskItems.length === 0 ? (
            <p className="text-sm text-fg-dim">No tasks planned yet.</p>
          ) : (
            <ul className="divide-y divide-line">
              {taskItems.map((t) => (
                <li key={t.id} className="flex items-center justify-between py-2">
                  <div className="min-w-0">
                    <div className="text-sm">{t.title}</div>
                    <div className="mono text-xs text-fg-dim">
                      {t.required_specialization ?? "—"}
                    </div>
                  </div>
                  <StatusBadge status={t.status} />
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-lg border border-line bg-graphite-900 p-4">
          <h2 className="mb-2 text-sm font-medium">Agents</h2>
          {agentItems.length === 0 ? (
            <p className="text-sm text-fg-dim">No agents assigned yet.</p>
          ) : (
            <ul className="divide-y divide-line">
              {agentItems.map((a) => (
                <li key={a.id} className="flex items-center justify-between py-2">
                  <div className="min-w-0">
                    <div className="mono text-sm">{a.agent_id.slice(0, 8)}</div>
                    <div className="text-xs text-fg-dim">{a.current_activity}</div>
                  </div>
                  <StatusBadge status={a.state} />
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-lg border border-line bg-graphite-900 p-4">
          <h2 className="mb-2 text-sm font-medium">Verification</h2>
          {verItems.length === 0 ? (
            <p className="text-sm text-fg-dim">Nothing verified yet.</p>
          ) : (
            <ul className="divide-y divide-line">
              {verItems.map((v) => (
                <li key={v.id} className="flex items-center justify-between py-2">
                  <span className="mono text-xs text-fg-dim">{v.id.slice(0, 8)}</span>
                  <StatusBadge status={v.status} />
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-lg border border-line bg-graphite-900 p-4">
          <h2 className="mb-2 text-sm font-medium">Executions</h2>
          {execItems.length === 0 ? (
            <p className="text-sm text-fg-dim">No executions yet.</p>
          ) : (
            <ul className="divide-y divide-line">
              {execItems.map((e) => (
                <li key={e.id} className="py-2">
                  <div className="flex items-center justify-between">
                    <span className="text-sm">{e.action_summary}</span>
                    <StatusBadge status={e.status} />
                  </div>
                  <div className="mono mt-0.5 text-xs text-fg-dim">
                    {e.tool} · {e.action_class}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-lg border border-line bg-graphite-900 p-4">
          <h2 className="mb-2 text-sm font-medium">Evidence</h2>
          {evItems.length === 0 ? (
            <p className="text-sm text-fg-dim">No evidence collected.</p>
          ) : (
            <ul className="divide-y divide-line">
              {evItems.map((ev) => (
                <li key={ev.id} className="py-2">
                  <div className="mono text-xs text-accent">{ev.kind}</div>
                  <div className="text-sm text-fg-muted">{ev.content}</div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <section className="mt-6 rounded-lg border border-line bg-graphite-900 p-4">
        <h2 className="mb-2 text-sm font-medium">Event history</h2>
        {historyItems.length === 0 ? (
          <p className="text-sm text-fg-dim">No events yet.</p>
        ) : (
          <ul className="max-h-80 divide-y divide-line overflow-y-auto">
            {historyItems.map((h) => (
              <li key={h.seq} className="flex items-center gap-3 py-1.5">
                <span className="mono w-16 shrink-0 text-xs text-fg-dim">#{h.seq}</span>
                <span className="mono w-48 shrink-0 text-xs text-accent">{h.type}</span>
                <span className="text-xs text-fg-muted">{h.actor_type}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
