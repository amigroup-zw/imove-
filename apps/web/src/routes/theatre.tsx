import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import { api } from "@/lib/api";
import { openStream } from "@/lib/sse";
import { reduceAgentStates, type AgentState } from "@/lib/agentStates";
import type { EventEnvelope } from "@/lib/types";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty";
import { StatusDot } from "@/components/ui/status";
import { cn } from "@/lib/utils";

interface Agent {
  id: string;
  name: string;
  specialization: string;
  runtime_adapter: string;
  status: string;
}

const STATE_COLORS: Record<AgentState, string> = {
  IDLE: "#6b7280",
  ASSIGNED: "#60a5fa",
  INVESTIGATING: "#22d3ee",
  REASONING: "#a78bfa",
  DEBATING: "#e879f9",
  EXECUTING: "#f97316",
  WAITING: "#fbbf24",
  VERIFYING: "#2dd4bf",
  COMPLETED: "#34d399",
  BLOCKED: "#f87171",
  FAILED: "#ef4444",
};

type AgentNodeData = {
  specialization: string;
  state: AgentState;
  activity: string;
};

function AgentNode({ data, selected }: NodeProps<Node<AgentNodeData>>) {
  const color = STATE_COLORS[data.state];
  return (
    <div
      className="rounded-lg border bg-graphite-900 px-3 py-2.5 transition-shadow"
      style={{
        borderColor: selected ? color : "var(--color-line)",
        boxShadow: selected ? `0 0 0 1px ${color}, 0 8px 24px -12px ${color}` : undefined,
        width: 168,
      }}
    >
      <Handle type="target" position={Position.Left} style={{ background: color, width: 6, height: 6 }} />
      <div className="flex items-center gap-2">
        <span className="h-2 w-2 rounded-full" style={{ background: color }} />
        <span className="mono truncate text-[11px] font-medium text-fg">{data.specialization}</span>
      </div>
      <div className="mono mt-1.5 text-[10px]" style={{ color }}>{data.state}</div>
      <div className="mt-1 truncate text-[10px] text-fg-dim">{data.activity || "—"}</div>
      <Handle type="source" position={Position.Right} style={{ background: color, width: 6, height: 6 }} />
    </div>
  );
}

const nodeTypes = { agentNode: AgentNode };

type Filter = "all" | "collab" | "execution" | "verification";

const FILTERS: { id: Filter; label: string; test: (t: string) => boolean }[] = [
  { id: "all", label: "All", test: () => true },
  { id: "collab", label: "Collaboration", test: (t) => t.startsWith("agent.") || t.startsWith("decision.") },
  { id: "execution", label: "Execution", test: (t) => t.startsWith("execution.") || t.startsWith("approval.") },
  { id: "verification", label: "Verification", test: (t) => t.startsWith("verification.") || t.startsWith("evidence.") },
];

/** Agent Theatre — immersive, event-driven collaboration view (document 10 §3B). */
export function AgentTheatre() {
  const [events, setEvents] = useState<EventEnvelope[]>([]);
  const [selectedAgent, setSelectedAgent] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const streamRef = useRef<ReturnType<typeof openStream> | null>(null);

  const agents = useQuery({
    queryKey: ["agents"],
    queryFn: () => api.get<Agent[]>("/api/v1/agents"),
  });

  useEffect(() => {
    streamRef.current = openStream("/api/v1/stream", {
      onEvent: (event) => setEvents((prev) => [event, ...prev].slice(0, 500)),
    });
    return () => streamRef.current?.close();
  }, []);

  const presence = useMemo(() => reduceAgentStates(events), [events]);

  const { nodes, edges } = useMemo(() => {
    const list = agents.data ?? [];
    const nodeList: Node<AgentNodeData>[] = list.map((a, i) => {
      const p = presence.get(a.id);
      return {
        id: a.id,
        type: "agentNode",
        position: { x: (i % 4) * 220, y: Math.floor(i / 4) * 150 },
        data: {
          specialization: a.specialization,
          state: p?.state ?? "IDLE",
          activity: p?.lastEventType.replace(/^agent\./, "").replace(/^execution\./, "") ?? "",
        },
      };
    });

    const edgeList: Edge[] = [];
    for (const e of events) {
      if (e.type === "agent.delegation.created") {
        const delegator = e.actor.type === "agent" ? e.actor.id : null;
        const delegatee = e.payload?.delegatee_agent_id;
        if (typeof delegator === "string" && typeof delegatee === "string") {
          edgeList.push({
            id: e.id,
            source: delegator,
            target: delegatee,
            animated: true,
            label: "delegated",
            labelStyle: { fill: "#6b7280", fontSize: 9 },
            style: { stroke: "var(--color-graphite-500)" },
          });
        }
      }
    }
    return { nodes: nodeList, edges: edgeList };
  }, [agents.data, presence, events]);

  const inspectorAgent = agents.data?.find((a) => a.id === selectedAgent);
  const inspectorPresence = selectedAgent ? presence.get(selectedAgent) : undefined;
  const agentEvents = selectedAgent
    ? events.filter((e) => (e.actor.type === "agent" && e.actor.id === selectedAgent) || e.payload?.agent_id === selectedAgent).slice(0, 12)
    : [];

  const filteredEvents = events.filter((e) => FILTERS.find((f) => f.id === filter)?.test(e.type)).slice(0, 40);

  return (
    <div className="p-6">
      <header className="mb-5 flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Agent Theatre</h1>
          <p className="mt-1 text-sm text-fg-muted">
            A live reconstruction of real backend events. Nothing here is simulated.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span className="mono text-[10px] uppercase tracking-wide text-fg-dim">{events.length} events</span>
          {events.length > 0 && <StatusDot state="ok" pulse className="h-2.5 w-2.5" />}
        </div>
      </header>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-4">
        {/* Graph */}
        <div className="panel relative h-[560px] overflow-hidden xl:col-span-3">
          {nodes.length === 0 ? (
            <EmptyState
              icon={<span className="text-2xl">◇</span>}
              title="No agents registered"
              hint="Agents appear here once the backend has registered them."
            />
          ) : (
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={nodeTypes}
              onNodeClick={(_, node) => setSelectedAgent(node.id)}
              onPaneClick={() => setSelectedAgent(null)}
              fitView
              proOptions={{ hideAttribution: true }}
              minZoom={0.3}
              maxZoom={1.5}
            >
              <Background color="#1b1e25" gap={20} size={1} />
              <Controls showInteractive={false} />
            </ReactFlow>
          )}

          {/* Legend */}
          <div className="pointer-events-none absolute bottom-3 left-3 rounded-md border border-line bg-graphite-950/85 p-2.5 backdrop-blur">
            <div className="mb-1.5 text-[9px] font-semibold uppercase tracking-widest text-fg-dim">States</div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-1">
              {(["IDLE", "ASSIGNED", "INVESTIGATING", "REASONING", "DEBATING", "EXECUTING", "WAITING", "VERIFYING", "COMPLETED", "BLOCKED"] as AgentState[]).map((s) => (
                <div key={s} className="flex items-center gap-1.5">
                  <span className="h-1.5 w-1.5 rounded-full" style={{ background: STATE_COLORS[s] }} />
                  <span className="mono text-[9px] text-fg-muted">{s}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right column */}
        <div className="flex flex-col gap-5">
          {/* Inspector */}
          <Card>
            <CardHeader action={inspectorAgent ? <Badge tone="accent">INSPECTING</Badge> : undefined}>
              Inspector
            </CardHeader>
            {!inspectorAgent ? (
              <div className="px-4 py-6 text-center text-xs text-fg-dim">
                Select an agent node to inspect its state and activity.
              </div>
            ) : (
              <div className="space-y-3 p-4">
                <div className="flex items-center justify-between">
                  <span className="mono text-sm font-medium">{inspectorAgent.specialization}</span>
                  <StatusBadge status={inspectorPresence?.state ?? "IDLE"} />
                </div>
                <div className="mono truncate text-[10px] text-fg-dim">{inspectorAgent.id}</div>
                <div className="text-[11px] text-fg-muted">
                  Adapter: <span className="mono text-fg">{inspectorAgent.runtime_adapter}</span>
                </div>
                <div className="border-t border-line pt-2">
                  <div className="mb-1 text-[10px] uppercase tracking-wide text-fg-dim">Agent events</div>
                  {agentEvents.length === 0 ? (
                    <p className="text-[11px] text-fg-dim">No events for this agent yet.</p>
                  ) : (
                    <ul className="space-y-1">
                      {agentEvents.map((e) => (
                        <li key={`${e.seq}-${e.id}`} className="mono truncate text-[10px] text-accent">
                          {e.type}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </Card>

          {/* Event feed */}
          <Card className="flex min-h-0 flex-1 flex-col">
            <CardHeader action={<span className="mono text-[10px] text-fg-dim">LIVE</span>}>
              Event stream
            </CardHeader>
            <div className="flex gap-1 border-b border-line px-2 py-2">
              {FILTERS.map((f) => (
                <button
                  key={f.id}
                  onClick={() => setFilter(f.id)}
                  className={cn(
                    "rounded px-2 py-1 text-[10px] font-medium transition-colors",
                    filter === f.id
                      ? "bg-graphite-700 text-fg"
                      : "text-fg-dim hover:text-fg",
                  )}
                >
                  {f.label}
                </button>
              ))}
            </div>
            <ul className="max-h-[320px] min-h-0 divide-y divide-line overflow-y-auto">
              {filteredEvents.length === 0 ? (
                <li className="px-4 py-10 text-center text-xs text-fg-dim">Waiting for events…</li>
              ) : (
                filteredEvents.map((e) => (
                  <li key={`${e.seq}-${e.id}`} className="px-4 py-2">
                    <div className="mono text-[10px] text-accent">{e.type}</div>
                    <div className="mt-0.5 flex items-center justify-between text-[10px] text-fg-dim">
                      <span>{e.actor.type}</span>
                      <span className="mono">#{e.seq}</span>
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
