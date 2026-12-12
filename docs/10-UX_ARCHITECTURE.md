# 10 — UX Architecture

> Status: Architecture specification (v1.0)

Information architecture, user journeys, screen definitions, interaction
patterns and the **Agent Theatre event-to-visual-state specification**.

---

## 1. Visual direction

- **Premium dark interface** — graphite (`#16181d`) and deep navy (`#0f1420`)
  foundations.
- **Restrained orange accent** (`#f97316`, used sparingly for emphasis, active
  states, and critical signals) — never as a fill-all.
- **Information-dense but understandable** — tight spacing, clear hierarchy.
- **Precise typography** — a single sans (e.g. Inter) with tabular numerals for
  metrics and a mono face for IDs, event types, and technical detail.
- **Functional motion only** — state transitions, not decorative animation.
- **No generic SaaS dashboard aesthetic** — no pastel cards, no gradient hero.

---

## 2. Information architecture (navigation)

```
imove
├── Mission Control      (operational overview)
├── Missions             (list + access to a Mission)
│   └── Mission Workspace (per-mission detail)
│        ├── Objective · Context · Plan · Tasks · Agents
│        ├── Execution history · Evidence · Decisions · Artifacts
│        └── Verification results · Interventions
├── Agent Theatre        (per-mission immersive collaboration)
├── Approvals            (pending human decisions)
├── Memory               (persistent intelligence)
└── Settings             (agents registry, runtime config, budget)
```

Top-level: **Mission Control**, **Missions**, **Agent Theatre**, **Approvals**,
**Memory**, **Settings**. The Agent Theatre and Mission Workspace are both
mission-scoped views; Theatre is the immersive event/activity view, Workspace is
the structured detail view. Navigation between them preserves the selected
mission.

---

## 3. Three primary experiences

### A. Mission Control (operational overview)

Communicates, at a glance, **real** operational state (all derived from backend
events/state, never fabricated):

| Zone | Content | Source |
|---|---|---|
| Active missions | list with status + health | `GET /missions` + `mission.status.changed` |
| Mission health | blocked/at-risk indicator | derived from tasks/verifications |
| Current priorities | ordered by recent activity/deadline | mission state + events |
| Agent availability | agents IDLE vs busy vs blocked | `agent_assignments.state` |
| Work in progress | tasks currently EXECUTING | `execution.started` (no `completed`) |
| Blocked operations | missions/tasks BLOCKED with reason | `mission.blocked` |
| Pending approvals | approvals awaiting decision | `GET /approvals?status=pending` |
| Recently verified | latest `verification.passed` | verification events |

### B. Agent Theatre (immersive collaboration)

The distinctive view. Shows active agents and **genuine** collaboration
reconstructed from events. Includes a graph (React Flow) of agents and their
relationships, plus a live activity stream.

**Definition of "genuine":** every visual state, message, proposal, objection,
delegation and verdict maps to a backend event. If no event exists, nothing is
rendered. The system never invents activity to look busy.

### C. Mission Workspace (detailed view)

Structured detail of one mission: objective, context, plan, task graph,
assignments, execution history, evidence, decisions, artifacts, verification
results, and human interventions. This is the "source-of-truth" view; the
Theatre is its live/relational projection.

---

## 4. Agent Theatre: event-to-visual-state mapping

This is the **contract** that keeps the interface truthful. The UI renders a
state only when the corresponding event (or a later state derived from it) has
been observed for that agent.

| Agent state (visual) | Entering event(s) | Visual treatment | Exit event(s) |
|---|---|---|---|
| `IDLE` | `agent.registered` | dim node, "available" | `agent.assigned` |
| `ASSIGNED` | `agent.assigned` | node lit, task label | `agent.investigation.started`, `execution.started` |
| `INVESTIGATING` | `agent.investigation.started` | activity spinner, "researching" | `agent.proposal.submitted`, `evidence.discovered` (→ REASONING) |
| `REASONING` | `agent.proposal.submitted` | node pulse, proposal link | `agent.objection.raised` (→ DEBATING), `execution.started`, `verification.requested` |
| `DEBATING` | `agent.objection.raised` / `agent.proposal.revised` | two+ nodes, edge = objection/evidence | `agent.evaluation.completed`, `decision.recorded` |
| `EXECUTING` | `execution.started` | progress bar, tool name | `execution.completed`, `execution.failed` |
| `WAITING` | `approval.requested` (or dependency) | amber "awaiting approval" | `execution.authorization.granted/denied` |
| `VERIFYING` | `verification.requested` | scan indicator, "checking" | `verification.passed`/`verification.rejected` |
| `COMPLETED` | `verification.passed` | green/neutral check, done | (terminal for task) |
| `BLOCKED` | `mission.blocked` or `execution.failed`(no retry) | red outline, reason | `decision.recorded`/approval → new state |
| `FAILED` | `execution.failed`(final) | red, terminal | (terminal for task) |

**Mapping rules:**
1. State is the result of reducing the mission's event stream per agent
   (an event → state reducer, deterministic and testable).
2. A state is shown only if its entering event has been observed and no later
   event has moved the agent on.
3. Disagreement is shown as an **open edge** labelled with the objection's
   evidence; it is only closed by `decision.recorded` (never auto-resolved).
4. The UI re-derives state from `Last-Event-ID` replay after reconnection, so
   it can always reconstruct the true picture.

---

## 5. Interaction patterns

- **Approval prompt:** a blocking, high-contrast prompt with the action summary,
  risk class, and context; grant/reject are explicit and logged.
- **Live updates:** SSE → `invalidateQueries` (server state) + the Agent Theatre
  reducer (agent states). No client-authoritative activity.
- **Reconnection:** automatic with `Last-Event-ID` replay; a subtle "replaying
  missed events" indicator; never a blank flash.
- **Density control:** Mission Control supports a compact/expanded toggle; the
  Theatre is immersive by default.
- **Empty/loading states:** reflect actual backend state (e.g. "no agents
  assigned") — not skeleton-spinner theatre.

---

## 6. Accessibility and performance

- Keyboard-navigable; focus-visible states; sufficient contrast in dark theme.
- Event stream rendering is virtualised for long histories.
- Reduce-motion respected (functional motion collapses to instant state changes).
- All live numbers use tabular numerals to prevent layout shift.

---

## 7. Acceptance criteria (UX truthfulness)

- The Agent Theatre renders **zero** fabricated activity: with a deterministic
  adapter and a scripted mission, the rendered states exactly match the scripted
  event sequence.
- Killing the SSE connection and reconnecting reconstructs identical state via
  `Last-Event-ID`.
- A disagreement remains visibly open until a `decision.recorded` event closes it.
- A pending approval is visible in Mission Control and blocks its execution in
  the Theatre until granted/denied.
