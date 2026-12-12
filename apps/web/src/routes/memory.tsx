import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, Trash2 } from "lucide-react";

import { api } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty";
import { cn } from "@/lib/utils";

interface MemoryRecord {
  id: string;
  kind: string;
  content: string;
  confidence: number;
  status: string;
  supersedes_id: string | null;
}

const KINDS = ["fact", "context", "inference", "claim", "lesson"] as const;
const KIND_TONE: Record<string, "ok" | "info" | "warn" | "violet" | "accent"> = {
  fact: "ok",
  context: "info",
  inference: "violet",
  claim: "warn",
  lesson: "accent",
};

/** Memory — persistent intelligence with provenance and correction. */
export function Memory() {
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<string>("fact");
  const [content, setContent] = useState("");

  const records = useQuery({
    queryKey: ["memory", kind],
    queryFn: () => api.get<MemoryRecord[]>(`/api/v1/memory?kind=${kind}`),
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
      <header className="mb-5">
        <h1 className="text-xl font-semibold tracking-tight">Memory</h1>
        <p className="mt-1 text-sm text-fg-muted">
          Durable facts, context, inference, claims and lessons — with provenance and correction.
        </p>
      </header>

      <Card className="mb-5">
        <CardHeader>Record memory</CardHeader>
        <div className="p-4">
          <div className="mb-3 flex flex-wrap gap-1.5">
            {KINDS.map((k) => (
              <button
                key={k}
                onClick={() => setKind(k)}
                className={cn(
                  "rounded border px-2.5 py-1 text-[11px] font-medium capitalize transition-colors",
                  kind === k
                    ? "border-accent/40 bg-accent-dim text-accent"
                    : "border-line text-fg-dim hover:text-fg",
                )}
              >
                {k}
              </button>
            ))}
          </div>
          <div className="flex gap-2">
            <input
              className="h-9 flex-1 rounded-md border border-line bg-graphite-950 px-3 text-sm placeholder:text-fg-dim focus:border-accent/50 focus:outline-none"
              placeholder="Record a fact or lesson…"
              value={content}
              onChange={(e) => setContent(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && content.trim()) create.mutate();
              }}
            />
            <button
              onClick={() => create.mutate()}
              disabled={!content.trim() || create.isPending}
              className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-4 text-[13px] font-medium text-graphite-950 hover:bg-accent-soft disabled:opacity-40"
            >
              <Plus className="h-4 w-4" /> Record
            </button>
          </div>
        </div>
      </Card>

      <Card>
        <CardHeader action={<span className="mono text-[10px] text-fg-dim">{items.length} records</span>}>
          {kind.charAt(0).toUpperCase() + kind.slice(1)} records
        </CardHeader>
        {items.length === 0 ? (
          <EmptyState icon={<Search className="h-6 w-6" />} title="No records" hint="Record one above." />
        ) : (
          <ul className="divide-y divide-line">
            {items.map((r) => (
              <li key={r.id} className="flex items-start justify-between gap-3 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <Badge tone={KIND_TONE[r.kind] ?? "neutral"} className="mono">{r.kind}</Badge>
                    <span className="mono text-[10px] text-fg-dim">
                      {(r.confidence * 100).toFixed(0)}% confidence
                    </span>
                    {r.supersedes_id && <span className="mono text-[10px] text-fg-dim">corrected</span>}
                  </div>
                  <p className="mt-1.5 text-[13px] leading-relaxed text-fg">{r.content}</p>
                  <div className="mono mt-1 text-[10px] text-fg-dim">{r.id.slice(0, 8)}</div>
                </div>
                <button
                  onClick={() => remove.mutate(r.id)}
                  className="rounded p-1.5 text-fg-dim hover:bg-err/10 hover:text-err"
                  title="Delete (right-to-erasure)"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
