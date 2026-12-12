/** Shared client types (mirror the backend event envelope, document 05 §2). */

export interface EventEnvelope {
  id: string;
  type: string;
  version: number;
  occurred_at: string;
  correlation_id: string;
  causation_id: string | null;
  actor: { type: "user" | "agent" | "system"; id: string | null };
  aggregate: { type: string; id: string; version: number };
  payload: Record<string, unknown>;
  seq: number;
}

export interface Mission {
  id: string;
  org_id: string;
  title: string;
  status: string;
  raw_intention: string;
  objective: string | null;
  budget_minor: number | null;
  created_at: string;
}

export interface MissionList {
  items: Mission[];
  next_cursor: string | null;
}
