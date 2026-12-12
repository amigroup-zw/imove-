import { useEffect, useRef, useState } from "react";
import { Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, ShieldAlert } from "lucide-react";

import { api } from "@/lib/api";
import { openStream } from "@/lib/sse";
import type { EventEnvelope, Mission, MissionList } from "@/lib/types";
import { Button } from "@/components/ui/button";

interface Agent {
  id: string;
  name: string;
  specialization: string;
  status: string;
}

interface Approval {
  id: string;
  status: string;
  action_class: string;
}

/** Mission Control — the operational overview (document 10 §3A). */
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
        setEvents((prev) => [event, ...prev].slice(0, 50));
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
  const recentVerified = events.filter((e) => e.type === "verification.passed").slice(0, 3);

  return (
    <div className="p-6">
      <header className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight">Mission Control</h1>
        <p className="text-sm text-fg-muted">Operational overview of active missions.</p>
      </header>

      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-lg border border-line bg-graphite-900 p-4">
          <div className="text-xs uppercase tracking-wide text-fg-dim">Active missions</div>
          <div className="tabular mt-1 text-2xl font-semibold">{items.length}</div>
        </div>
        <Link
          to="/approvals"
          className="rounded-lg border border-line bg-graphite-900 p-4 hover:bg-graphite-850"
        >
          <div className="flex items-center gap-1 text-xs uppercase tracking-wide text-fg-dim">
            <ShieldAlert className="h-3 w-3" /> Pending approvals
          </div>
          <div className="tabular mt-1 text-2xl font-semibold text-warn">
            {pendingApprovals.length}
          </div>
        </Link>
        <div className="rounded-lg border border-line bg-graphite-900 p-4">
          <div className="text-xs uppercase tracking-wide text-fg-dim">Registered agents</div>
          <div className="tabular mt-1 text-2xl font-semibold">{agents.data?.length ?? 0}</div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <div className="mb-4 rounded-lg border border-line bg-graphite-900 p-4">
            <label className="mb-2 block text-xs uppercase tracking-wide text-fg-muted">
              New intention
            </label>
            <textarea
              className="mb-3 w-full resize-none rounded-md border border-line bg-graphite-950 px-3 py-2 text-sm"
              rows={3}
              placeholder="Research and summarise the current state of…"
              value={intention}
              onChange={(e) => setIntention(e.target.value)}
            />
            <Button onClick={() => create.mutate()} disabled={!intention.trim() || create.isPending}>
              <Plus className="h-4 w-4" />
              {create.isPending ? "Creating…" : "Create mission"}
            </Button>
            {create.isError && (
              <p className="mt-2 text-xs text-err">{(create.error as Error).message}</p>
            )}
          </div>

          <div className="overflow-hidden rounded-lg border border-line">
            <div className="border-b border-line bg-graphite-900 px-4 py-2 text-sm font-medium">
              Missions
            </div>
            {items.length === 0 ? (
              <div className="px-4 py-8 text-center text-sm text-fg-dim">
                {missions.isLoading ? "Loading…" : "No missions yet."}
              </div>
            ) : (
              <ul className="divide-y divide-line">
                {items.map((m) => (
                  <li key={m.id}>
                    <Link
                      to="/missions/$missionId"
                      params={{ missionId: m.id }}
                      className="flex items-center justify-between px-4 py-3 hover:bg-graphite-850"
                    >
                      <div className="min-w-0">
                        <div className="truncate text-sm">{m.title}</div>
                        <div className="truncate text-xs text-fg-dim">{m.raw_intention}</div>
                      </div>
                      <span className="ml-4 shrink-0 rounded-full border border-line px-2 py-0.5 text-xs text-fg-muted">
                        {m.status}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        <div className="flex flex-col gap-6">
          <div className="rounded-lg border border-line bg-graphite-900">
            <div className="border-b border-line px-4 py-2 text-sm font-medium">Recently verified</div>
            {recentVerified.length === 0 ? (
              <div className="px-4 py-6 text-center text-xs text-fg-dim">No verified outcomes yet.</div>
            ) : (
              <ul className="divide-y divide-line">
                {recentVerified.map((e) => (
                  <li key={`${e.seq}-${e.id}`} className="px-4 py-2">
                    <div className="mono text-xs text-ok">{e.type}</div>
                    <div className="text-xs text-fg-muted">seq #{e.seq}</div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded-lg border border-line bg-graphite-900">
            <div className="flex items-center justify-between border-b border-line px-4 py-2 text-sm font-medium">
              <span>Live events</span>
              <span className="inline-block h-2 w-2 rounded-full bg-accent" />
            </div>
            <ul className="max-h-72 divide-y divide-line overflow-y-auto">
              {events.length === 0 ? (
                <li className="px-4 py-6 text-center text-xs text-fg-dim">
                  Waiting for backend events…
                </li>
              ) : (
                events.map((e) => (
                  <li key={`${e.seq}-${e.id}`} className="px-4 py-2">
                    <div className="mono text-xs text-accent">{e.type}</div>
                    <div className="text-xs text-fg-muted">
                      {e.actor.type}
                      {e.actor.id ? ` · ${e.actor.id.slice(0, 8)}` : ""}
                    </div>
                  </li>
                ))
              )}
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
