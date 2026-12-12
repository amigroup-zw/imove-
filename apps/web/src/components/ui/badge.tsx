import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

type Tone = "neutral" | "accent" | "ok" | "warn" | "err" | "info" | "violet";

const TONES: Record<Tone, string> = {
  neutral: "border-line text-fg-muted bg-graphite-800/50",
  accent: "border-accent/30 text-accent bg-accent-dim",
  ok: "border-ok/30 text-ok bg-ok/10",
  warn: "border-warn/30 text-warn bg-warn/10",
  err: "border-err/30 text-err bg-err/10",
  info: "border-info/30 text-info bg-info/10",
  violet: "border-violet/30 text-violet bg-violet/10",
};

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: Tone;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium leading-none",
        TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

const STATUS_TONES: Record<string, Tone> = {
  COMPLETED: "ok",
  done: "ok",
  passed: "ok",
  succeeded: "ok",
  active: "ok",
  granted: "ok",
  BLOCKED: "err",
  FAILED: "err",
  failed: "err",
  rejected: "err",
  denied: "err",
  VERIFYING: "violet",
  REASONING: "violet",
  DEBATING: "violet",
  EXECUTING: "accent",
  INVESTIGATING: "info",
  ASSIGNED: "info",
  WAITING: "warn",
  PAUSED: "warn",
  pending: "warn",
  READY: "info",
  proposed: "info",
  IDLE: "neutral",
  superseded: "neutral",
};

export function StatusBadge({ status }: { status: string }) {
  return (
    <Badge tone={STATUS_TONES[status] ?? "neutral"} className="mono">
      {status}
    </Badge>
  );
}
