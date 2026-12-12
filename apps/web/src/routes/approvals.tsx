import { useState } from "react";
import { Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ShieldCheck, X } from "lucide-react";

import { api } from "@/lib/api";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty";
import { Tabs, TabPanel, type Tab } from "@/components/ui/tabs";

interface Approval {
  id: string;
  mission_id: string;
  execution_id: string | null;
  action_class: string;
  status: string;
  requested_at: string;
  decided_by_user_id: string | null;
  decided_at: string | null;
  rationale: string | null;
}

type Filter = "pending" | "all";

const CLASS_TONE: Record<string, "ok" | "warn" | "err"> = {
  read_only: "ok",
  reversible: "ok",
  external_communication: "warn",
  irreversible: "err",
  financial: "err",
};

/** Approvals — the human-in-the-loop authority gate (document 10 §5). */
export function Approvals() {
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<Filter>("pending");

  const approvals = useQuery({
    queryKey: ["approvals", filter],
    queryFn: () => api.get<{ items: Approval[] }>(`/api/v1/approvals${filter === "pending" ? "?status=pending" : "?status=granted"}`),
  });

  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "grant" | "reject" }) =>
      api.post<Approval>(`/api/v1/approvals/${id}/decide`, { decision }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["approvals"] }),
  });

  const items = approvals.data?.items ?? [];
  const tabs: Tab<Filter>[] = [
    { id: "pending", label: "Pending" },
    { id: "all", label: "Granted" },
  ];

  return (
    <div className="p-6">
      <header className="mb-5 flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Approvals</h1>
          <p className="mt-1 text-sm text-fg-muted">
            Server-enforced authority. No action runs until you decide.
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-md border border-warn/30 bg-warn/10 px-3 py-1.5">
          <ShieldCheck className="h-4 w-4 text-warn" />
          <span className="mono text-[11px] text-warn">HUMAN GATE</span>
        </div>
      </header>

      <Tabs tabs={tabs} active={filter} onChange={setFilter} className="mb-5" />

      <TabPanel>
        <Card>
          <CardHeader action={<span className="mono text-[10px] text-fg-dim">{items.length} items</span>}>
            {filter === "pending" ? "Awaiting your decision" : "Granted approvals"}
          </CardHeader>
          {items.length === 0 ? (
            <EmptyState
              icon={<ShieldCheck className="h-6 w-6" />}
              title={filter === "pending" ? "Nothing pending" : "No granted approvals"}
              hint={filter === "pending" ? "Risky agent actions will surface here for approval." : undefined}
            />
          ) : (
            <ul className="divide-y divide-line">
              {items.map((a) => (
                <li key={a.id} className="flex flex-wrap items-center justify-between gap-4 px-4 py-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <Badge tone={CLASS_TONE[a.action_class] ?? "neutral"} className="mono">
                        {a.action_class}
                      </Badge>
                      <StatusBadge status={a.status} />
                    </div>
                    <div className="mono mt-2 text-[10px] text-fg-dim">
                      approval {a.id.slice(0, 8)}
                      {a.execution_id ? ` · execution ${a.execution_id.slice(0, 8)}` : ""}
                    </div>
                    <Link
                      to="/missions/$missionId"
                      params={{ missionId: a.mission_id }}
                      className="mono mt-1 inline-block text-[10px] text-accent hover:underline"
                    >
                      mission {a.mission_id.slice(0, 8)} →
                    </Link>
                    <div className="mt-1.5 text-[11px] text-fg-muted">
                      Requested {new Date(a.requested_at).toLocaleString()}
                    </div>
                  </div>
                  {a.status === "pending" && (
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => decide.mutate({ id: a.id, decision: "grant" })}
                        disabled={decide.isPending}
                        className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-4 text-[13px] font-medium text-graphite-950 hover:bg-accent-soft disabled:opacity-40"
                      >
                        <Check className="h-4 w-4" /> Grant
                      </button>
                      <button
                        onClick={() => decide.mutate({ id: a.id, decision: "reject" })}
                        disabled={decide.isPending}
                        className="inline-flex h-9 items-center gap-2 rounded-md border border-err/30 px-4 text-[13px] font-medium text-err hover:bg-err/10 disabled:opacity-40"
                      >
                        <X className="h-4 w-4" /> Reject
                      </button>
                    </div>
                  )}
                  {a.status !== "pending" && (
                    <div className="text-[11px] text-fg-dim">
                      {a.decided_at ? new Date(a.decided_at).toLocaleString() : ""}
                      {a.rationale ? ` · ${a.rationale}` : ""}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
        {decide.isError && <p className="mt-3 text-xs text-err">{(decide.error as Error).message}</p>}
      </TabPanel>
    </div>
  );
}
