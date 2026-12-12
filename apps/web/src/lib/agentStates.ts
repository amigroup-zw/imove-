/** Agent Theatre event → state reducer (document 10 §4).

This is the *truthfulness contract*: a visual agent state is derived ONLY from
real backend events. No event → no state. The mapping is deterministic and
testable, and mirrors document 10 §4 exactly.
*/

import type { EventEnvelope } from "./types";

export type AgentState =
  | "IDLE"
  | "ASSIGNED"
  | "INVESTIGATING"
  | "REASONING"
  | "DEBATING"
  | "EXECUTING"
  | "WAITING"
  | "VERIFYING"
  | "COMPLETED"
  | "BLOCKED"
  | "FAILED";

export interface AgentPresence {
  state: AgentState;
  lastEventType: string;
}

function agentIdOf(event: EventEnvelope): string | null {
  if (event.actor.type === "agent" && event.actor.id) return event.actor.id;
  const payloadAgent = event.payload?.agent_id;
  if (typeof payloadAgent === "string") return payloadAgent;
  return null;
}

const STATE_BY_TYPE: Record<string, AgentState> = {
  "agent.assigned": "ASSIGNED",
  "agent.investigation.started": "INVESTIGATING",
  "agent.proposal.submitted": "REASONING",
  "agent.objection.raised": "DEBATING",
  "agent.proposal.revised": "DEBATING",
  "execution.started": "EXECUTING",
  "approval.requested": "WAITING",
  "execution.authorization.requested": "WAITING",
  "verification.requested": "VERIFYING",
  "verification.passed": "COMPLETED",
  "mission.blocked": "BLOCKED",
  "execution.failed": "FAILED",
};

const TERMINAL_RESETS: Record<string, AgentState> = {
  "execution.authorization.granted": "EXECUTING",
  "execution.authorization.denied": "BLOCKED",
};

export function reduceAgentStates(events: EventEnvelope[]): Map<string, AgentPresence> {
  const states = new Map<string, AgentPresence>();

  for (const event of events) {
    const agentId = agentIdOf(event);
    if (agentId === null) continue;

    // Registered agents start IDLE.
    if (event.type === "agent.registered") {
      if (!states.has(agentId)) {
        states.set(agentId, { state: "IDLE", lastEventType: event.type });
      }
      continue;
    }

    // Terminal resets first (grant -> back to executing).
    if (TERMINAL_RESETS[event.type]) {
      states.set(agentId, { state: TERMINAL_RESETS[event.type], lastEventType: event.type });
      continue;
    }

    const next = STATE_BY_TYPE[event.type];
    if (next) {
      states.set(agentId, { state: next, lastEventType: event.type });
    }
  }

  return states;
}
