import { describe, expect, it } from "vitest";

import { reduceAgentStates } from "./agentStates";
import type { EventEnvelope } from "./types";

let seq = 0;

function ev(
  type: string,
  actorType: "user" | "agent" | "system",
  actorId: string | null,
  payload: Record<string, unknown> = {},
): EventEnvelope {
  return {
    id: `e${seq++}`,
    type,
    version: 1,
    occurred_at: new Date().toISOString(),
    correlation_id: "m1",
    causation_id: null,
    actor: { type: actorType, id: actorId },
    aggregate: { type: "x", id: "a1", version: 1 },
    payload,
    seq: seq,
  };
}

describe("reduceAgentStates", () => {
  it("derives states only from real events", () => {
    const events = [
      ev("agent.registered", "agent", "ag1"),
      ev("agent.assigned", "agent", "ag1"),
      ev("execution.started", "agent", "ag1"),
      ev("verification.requested", "agent", "ag2"),
    ];
    const states = reduceAgentStates(events);
    expect(states.get("ag1")?.state).toBe("EXECUTING");
    expect(states.get("ag2")?.state).toBe("VERIFYING");
  });

  it("marks verification.passed as COMPLETED", () => {
    const events = [
      ev("verification.requested", "agent", "ag1"),
      ev("verification.passed", "agent", "ag1"),
    ];
    const states = reduceAgentStates(events);
    expect(states.get("ag1")?.state).toBe("COMPLETED");
  });

  it("ignores events without an agent identity (no fabricated state)", () => {
    const events = [
      ev("mission.created", "user", "u1"),
      ev("mission.planned", "system", null),
    ];
    const states = reduceAgentStates(events);
    expect(states.size).toBe(0);
  });

  it("a denial moves the agent to BLOCKED", () => {
    const events = [
      ev("approval.requested", "agent", "ag1"),
      ev("execution.authorization.denied", "agent", "ag1"),
    ];
    const states = reduceAgentStates(events);
    expect(states.get("ag1")?.state).toBe("BLOCKED");
  });

  it("an unresolved objection leaves the agent DEBATING until a decision", () => {
    const events = [
      ev("agent.proposal.submitted", "agent", "ag1"),
      ev("agent.objection.raised", "agent", "ag2"),
    ];
    const states = reduceAgentStates(events);
    expect(states.get("ag1")?.state).toBe("REASONING");
    expect(states.get("ag2")?.state).toBe("DEBATING");
  });
});
