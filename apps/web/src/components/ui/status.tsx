import { cn } from "@/lib/utils";

const COLORS: Record<string, string> = {
  IDLE: "bg-fg-dim",
  ASSIGNED: "bg-info",
  INVESTIGATING: "bg-info",
  REASONING: "bg-violet",
  DEBATING: "bg-violet",
  EXECUTING: "bg-accent",
  WAITING: "bg-warn",
  VERIFYING: "bg-ok",
  COMPLETED: "bg-ok",
  BLOCKED: "bg-err",
  FAILED: "bg-err",
  ok: "bg-ok",
  error: "bg-err",
  warn: "bg-warn",
};

export function StatusDot({
  state,
  className,
  pulse = false,
}: {
  state: string;
  className?: string;
  pulse?: boolean;
}) {
  return (
    <span
      className={cn(
        "inline-block h-2 w-2 shrink-0 rounded-full",
        COLORS[state] ?? "bg-fg-dim",
        pulse && "motion-pulse",
        className,
      )}
      title={state}
    />
  );
}
