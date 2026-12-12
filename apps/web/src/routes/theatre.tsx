import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Background,
  Controls,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import { api } from "@/lib/api";
import { openStream } from "@/lib/sse";
import { reduceAgentStates, type AgentState } from "@/lib/agentStates";
import type { EventEnvelope } from "@/lib/types";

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

/**
 * Agent Theatre — the immersive collaboration view (document 10 §3B).
 *
 * Every node state and every event row is derived from real backend events via
 * the `reduceAgentStates` reducer. No fabricated activity.
 */
export function AgentTheatre() {
  const [events, setEvents] = useState<EventEnvelope[]>([]);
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
    const agentList = agents.data ?? [];
    const nodeList: Node[] = agentList.map((a, i) => {
      const p = presence.get(a.id);
      const state = p?.state ?? "IDLE";
      const color = STATE_COLORS[state];
      return {
        id: a.id,
        position: { x: (i % 4) * 220, y: Math.floor(i / 4) * 160 },
        data: { label: `${a.specialization}\n${state}` },
        style: {
          border: `1px solid ${color}`,
          background: "#12151c",
          color: "#e5e7eb",
          borderRadius: 8,
          width: 150,
          fontSize: 12,
          fontFamily: "var(--font-mono)",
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
            id: `${e.id}`,
            source: delegator,
            target: delegatee,
            animated: true,
            style: { stroke: "#2f333d" },
          });
        }
      }
    }
    return { nodes: nodeList, edges: edgeList };
  }, [agents.data, presence, events]);

  const latest = events.slice(0, 30);

  return (
    <div className="p-6">
      <header className="mb-4">
        <h1 className="text-xl font-semibold tracking-tight">Agent Theatre</h1>
        <p className="text-sm text-fg-muted">
          Reconstructed from real backend events — no fabricated activity.
        </p>
      </header>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="h-[560px] overflow-hidden rounded-lg border border-line bg-navy-950 lg:col-span-2">
          <ReactFlow nodes={nodes} edges={edges} fitView proOptions={{ hideAttribution: true }}>
            <Background color="#1b1e25" gap={20} />
            <Controls />
          </ReactFlow>
        </div>

        <div className="rounded-lg border border-line bg-graphite-900">
          <div className="border-b border-line px-4 py-2 text-sm font-medium">Live events</div>
          {latest.length === 0 ? (
            <div className="px-4 py-8 text-center text-sm text-fg-dim">
              No agent activity yet.
            </div>
          ) : (
            <ul className="max-h-[512px] divide-y divide-line overflow-y-auto">
              {latest.map((e) => (
                <li key={`${e.seq}-${e.id}`} className="px-4 py-2">
                  <div className="mono text-xs text-accent">{e.type}</div>
                  <div className="text-xs text-fg-muted">
                    {e.actor.type}
                    {e.actor.id ? ` · ${e.actor.id.slice(0, 8)}` : ""}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
