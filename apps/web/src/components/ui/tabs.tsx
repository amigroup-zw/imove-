import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export interface Tab<T extends string> {
  id: T;
  label: string;
  count?: number;
}

export function Tabs<T extends string>({
  tabs,
  active,
  onChange,
  className,
}: {
  tabs: Tab<T>[];
  active: T;
  onChange: (id: T) => void;
  className?: string;
}) {
  return (
    <div className={cn("flex gap-1 border-b border-line", className)}>
      {tabs.map((tab) => (
        <button
          key={tab.id}
          onClick={() => onChange(tab.id)}
          className={cn(
            "-mb-px border-b-2 px-3 py-2 text-xs font-medium transition-colors",
            active === tab.id
              ? "border-accent text-fg"
              : "border-transparent text-fg-muted hover:border-graphite-500 hover:text-fg",
          )}
        >
          {tab.label}
          {tab.count !== undefined && (
            <span className="mono ml-1.5 text-[10px] text-fg-dim">{tab.count}</span>
          )}
        </button>
      ))}
    </div>
  );
}

export function TabPanel({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("motion-in pt-4", className)}>{children}</div>;
}
