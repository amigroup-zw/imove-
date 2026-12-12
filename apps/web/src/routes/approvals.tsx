import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, X } from "lucide-react";

import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";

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

/** Approvals — the human-in-the-loop authority gate (document 10 §5). */
export function Approvals() {
  const queryClient = useQueryClient();

  const approvals = useQuery({
    queryKey: ["approvals"],
    queryFn: () => api.get<{ items: Approval[] }>("/api/v1/approvals"),
  });

  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "grant" | "reject" }) =>
      api.post<Approval>(`/api/v1/approvals/${id}/decide`, { decision }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
    },
  });

  const items = approvals.data?.items ?? [];

  return (
    <div className="p-6">
      <header className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight">Approvals</h1>
        <p className="text-sm text-fg-muted">
          Actions awaiting your decision. Authority is enforced server-side.
        </p>
      </header>

      <div className="overflow-hidden rounded-lg border border-line">
        <div className="border-b border-line bg-graphite-900 px-4 py-2 text-sm font-medium">
          Pending ({items.length})
        </div>
        {items.length === 0 ? (
          <div className="px-4 py-10 text-center text-sm text-fg-dim">
            {approvals.isLoading ? "Loading…" : "No pending approvals."}
          </div>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((a) => (
              <li key={a.id} className="flex items-center justify-between px-4 py-3">
                <div>
                  <div className="text-sm">
                    <span className="mono mr-2 rounded bg-graphite-800 px-1.5 py-0.5 text-xs text-warn">
                      {a.action_class}
                    </span>
                    <span className="mono text-xs text-fg-dim">{a.id.slice(0, 8)}</span>
                  </div>
                  <div className="mt-1 text-xs text-fg-muted">
                    Requested {new Date(a.requested_at).toLocaleString()}
                  </div>
                </div>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    onClick={() => decide.mutate({ id: a.id, decision: "grant" })}
                    disabled={decide.isPending}
                  >
                    <Check className="h-4 w-4" /> Grant
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() => decide.mutate({ id: a.id, decision: "reject" })}
                    disabled={decide.isPending}
                  >
                    <X className="h-4 w-4" /> Reject
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
