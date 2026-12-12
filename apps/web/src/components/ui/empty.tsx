import type { ReactNode } from "react";

export function EmptyState({
  icon,
  title,
  hint,
}: {
  icon?: ReactNode;
  title: string;
  hint?: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-4 py-14 text-center">
      {icon && <div className="mb-3 text-fg-dim">{icon}</div>}
      <p className="text-sm text-fg-muted">{title}</p>
      {hint && <p className="mt-1 max-w-sm text-xs text-fg-dim">{hint}</p>}
    </div>
  );
}
