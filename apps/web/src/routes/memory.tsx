import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";

import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";

interface MemoryRecord {
  id: string;
  kind: string;
  content: string;
  confidence: number;
  status: string;
  supersedes_id: string | null;
}

const KINDS = ["fact", "context", "inference", "claim", "lesson"];

/** Memory — persistent intelligence with provenance (document 10). */
export function Memory() {
  const queryClient = useQueryClient();
  const [kind, setKind] = useState("fact");
  const [content, setContent] = useState("");

  const records = useQuery({
    queryKey: ["memory"],
    queryFn: () => api.get<MemoryRecord[]>("/api/v1/memory"),
  });

  const create = useMutation({
    mutationFn: () => api.post<MemoryRecord>("/api/v1/memory", { kind, content, confidence: 1 }),
    onSuccess: () => {
      setContent("");
      void queryClient.invalidateQueries({ queryKey: ["memory"] });
    },
  });

  const remove = useMutation({
    mutationFn: (id: string) => api.delete<null>(`/api/v1/memory/${id}`),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["memory"] }),
  });

  const items = records.data ?? [];

  return (
    <div className="p-6">
      <header className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight">Memory</h1>
        <p className="text-sm text-fg-muted">
          Facts, context, inference, claims and lessons — with provenance and correction.
        </p>
      </header>

      <div className="mb-4 flex gap-2">
        <select
          className="rounded-md border border-line bg-graphite-950 px-3 py-2 text-sm"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
        >
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {k}
            </option>
          ))}
        </select>
        <input
          className="flex-1 rounded-md border border-line bg-graphite-950 px-3 py-2 text-sm"
          placeholder="Record a fact or lesson…"
          value={content}
          onChange={(e) => setContent(e.target.value)}
        />
        <Button onClick={() => create.mutate()} disabled={!content.trim() || create.isPending}>
          <Plus className="h-4 w-4" /> Record
        </Button>
      </div>

      <div className="overflow-hidden rounded-lg border border-line">
        {items.length === 0 ? (
          <div className="px-4 py-10 text-center text-sm text-fg-dim">
            {records.isLoading ? "Loading…" : "No memory records yet."}
          </div>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((r) => (
              <li key={r.id} className="flex items-start justify-between gap-3 px-4 py-3">
                <div className="min-w-0">
                  <span className="mono mr-2 rounded bg-graphite-800 px-1.5 py-0.5 text-xs text-accent">
                    {r.kind}
                  </span>
                  <span className="text-xs text-fg-dim">
                    {(r.confidence * 100).toFixed(0)}% conf
                  </span>
                  <p className="mt-1 text-sm">{r.content}</p>
                </div>
                <Button size="icon" variant="ghost" onClick={() => remove.mutate(r.id)}>
                  <Trash2 className="h-4 w-4" />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
