# 07 — Agent Architecture

> Status: Architecture specification (v1.0)

Agent lifecycle, capabilities, mandates, communication, delegation, runtime
adapters and structured reasoning. This defines *how agents behave*; document 08
defines *how the orchestrator drives them*.

---

## 1. What an agent is (and is not)

An **agent** is a *registered, specialised worker* with:

1. **Identity** — a registered definition (`agents` table).
2. **Specialisation** — what it is good at (`planner`, `researcher`, `writer`,
   `verifier`, `executor`).
3. **Capabilities** — the concrete tool surface it may use (`web_search`,
   `read_file`, `write_file`, `shell`, …), each with constraints.
4. **Mandate** — the policy text of what it may and may not do (read-only,
   reversible, etc.).
5. **Runtime adapter** — how its steps are computed (`deterministic`,
   `pydanticai`, `opencode_acp`).

An agent is **not**:
- A free-running daemon with its own authority.
- A holder of secrets or database credentials.
- An entity that can self-authorise risky actions or self-certify its work.
- An open-ended chatbot; its activity is scoped to a mission/task context.

---

## 2. Agent specialisations (first release)

| Specialisation | Responsibility | Typical mandate |
|---|---|---|
| `interpreter` | Clarify the objective, surface ambiguities | read-only; may ask the user |
| `context_collector` | Gather relevant context | read-only (search, read) |
| `planner` | Decompose objective into a task graph | propose plan; no execution |
| `researcher` | Investigate and produce evidence | read-only + web search |
| `writer` | Draft documents/artifacts | reversible (create draft files) |
| `executor` | Carry out authorised actions | class-gated (reversible→financial) |
| `verifier` | Independently validate outputs | read-only; may reject work |
| `evaluator` | Independently evaluate proposals | read-only; verdict only |

Verifier and evaluator agents are always **distinct** from the agent whose work
they check (no self-verification).

---

## 3. Agent lifecycle and state machine

### 3.1 States

```
IDLE ──assign──▶ ASSIGNED ──start──▶ INVESTIGATING
                                      │
                     ┌────────────────┼────────────────┐
                     ▼                ▼                ▼
                 REASONING        DEBATING         EXECUTING
                     │                │                │
                     └───────┬────────┘                │
                             ▼                         ▼
                          WAITING ◀────────────────────┘
                             │
                ┌────────────┼────────────┐
                ▼            ▼            ▼
             COMPLETED     BLOCKED      FAILED
```

| State | Meaning | Entering event |
|---|---|---|
| `IDLE` | registered, not assigned | `agent.registered` |
| `ASSIGNED` | assigned to a task | `agent.assigned` |
| `INVESTIGATING` | gathering context/evidence | `agent.investigation.started` |
| `REASONING` | analysing, forming proposals | `agent.proposal.submitted` |
| `DEBATING` | engaging with objections | `agent.objection.raised` / `agent.proposal.revised` |
| `EXECUTING` | running an authorised action | `execution.started` |
| `WAITING` | waiting on approval, input, or a dependency | `approval.requested` |
| `VERIFYING` | independently checking output | `verification.requested` |
| `COMPLETED` | task done and verified | `verification.passed` |
| `BLOCKED` | cannot proceed | `mission.blocked` (or `execution.failed` with no retry) |
| `FAILED` | terminal failure | `execution.failed` (final attempt) |

**Invariant:** the UI may only render a state that a corresponding backend event
has produced. State is stored on `agent_assignments.state` and transitions are
owned solely by the Orchestration Engine (see document 08).

### 3.2 Transitions are event-driven

The Orchestrator applies `agent.state.changed` events when an agent's state
changes, and every state change is caused by a real, durable event. A state can
only be entered when its guard is satisfied (e.g. `COMPLETED` requires a
`verification.passed` on the agent's task).

---

## 4. Capabilities and mandates

- **Capability = tool surface.** Each capability maps to a Tool Gateway action
  with an allow-list and resource limits (document 09).
- **Mandate = authority boundary.** Encoded as the maximum action class an
  agent may take without approval:
  - `interpreter`, `researcher`, `verifier`, `evaluator` → `read_only`.
  - `writer`, `planner` → `reversible`.
  - `executor` → `reversible` by default; `external_communication`,
    `irreversible`, `financial` always require human approval.
- Mandate is checked **twice**: at assignment (does this task fit the mandate?)
  and at execution (does this action fit the mandate + is it authorised?).

---

## 5. Communication

Agents communicate through **structured, persisted messages and artefacts**, not
free-form side channels. Three mechanisms:

1. **Messages** (`messages` table + `agent.message.sent`) — notes, questions,
   replies between agents or between user and agents. Structured `kind` and
   `refs` (links to tasks/proposals/evidence).
2. **Proposals/objections/evaluations** (the reasoning surface, section 6) —
   the mechanism for *deciding*, not just chatting.
3. **Delegation** (`agent.delegation.created`) — an agent creates a subtask and
   requests another agent. Delegation is a proposal to the orchestrator, which
   is the only actor that may actually assign work.

Communication is **mediated by the orchestrator and the event log**. An agent
cannot message another agent out-of-band; every message is a durable event, so
the Agent Theatre can reconstruct genuine conversation.

---

## 6. Structured collaborative reasoning

This is the heart of genuine collaboration — not simulated debate, not
majority vote.

### 6.1 The reasoning surface

| Artefact | Meaning | Event |
|---|---|---|
| **Proposal** | An agent's recommended course/answer with rationale | `agent.proposal.submitted` |
| **Evidence** | Durable, sourced facts supporting or opposing | `evidence.discovered` |
| **Objection** | A counterargument tied to specific evidence | `agent.objection.raised` |
| **Revised proposal** | A proposal amended to answer objections | `agent.proposal.revised` |
| **Evaluation** | An independent agent's verdict on a proposal | `agent.evaluation.completed` |
| **Decision** | The recorded outcome (who decided, why, with what evidence) | `decision.recorded` |

### 6.2 Rules (enforced by the Collaborative Reasoning module)

1. Every proposal **must cite evidence or state assumptions explicitly**. A
   proposal with no evidence is marked `unverified` and is not authoritative.
2. Objections **must reference evidence** (an `evidence_id`); unsupported
   objections are downgraded to "opinion".
3. A revised proposal **supersedes** the original (`supersedes_id`), preserving
   the full chain.
4. An **independent evaluator** (never the author) reviews each proposal and
   returns `support`/`oppose`/`abstain` with rationale.
5. **Consensus** is recorded *only* when all open objections are `resolved` or
   `overruled` with evidence. There is **no majority vote** as a substitute for
   correctness.
6. **Unresolved disagreement** is a first-class outcome: it is recorded and
   either escalated to the human or logged as a decision with an explicit
   "disagreement unresolved" marker. The system **never fabricates agreement**.

### 6.3 Evaluation vs. verification (distinct responsibilities)

- **Evaluation** judges the *quality of a proposal* (is this a sound plan/answer?).
- **Verification** judges the *truth of a completed execution* (does the output
  meet requirements and match reality?). Document 08 §5.

---

## 7. Runtime adapters

```
AgentRuntimeAdapter (interface)
  ├── run_step(context, tool_calls) -> StepResult
  ├── supports(capability) -> bool
  └── stream_step(context) -> AsyncIterator[StepChunk]
```

Implementations:

| Adapter | Purpose | Status |
|---|---|---|
| `DeterministicAdapter` | Scripted responses for tests/CI and demos | First release |
| `PydanticAIAgentAdapter` | LLM-backed reasoning/structured output | First release (pinned version) |
| `OpenCodeACPAdapter` | Delegate coding/terminal steps to a child `opencode acp` process | Candidate (post-first-release) |
| `HttpAgentAdapter` | Future: call an external agent service | Placeholder |

**Rules:**
- Adapters are **stateless** between `run_step` calls; all context is passed in.
- Adapters receive **no secrets** and **no direct DB access**; tool access flows
  through the Tool Gateway (document 09).
- A failed adapter call is an `execution.failed` event; the orchestrator owns
  retry/timeout policy, not the adapter.
- Because orchestration is adapter-agnostic, replacing an agent runtime never
  touches the orchestration or state-machine code (review question R9).

---

## 8. Delegation

1. An agent emits `agent.delegation.created` proposing a subtask + suggested
   delegatee (with rationale).
2. The **orchestrator** validates: is the subtask within the mission plan? Is
   the delegatee capable and mandated? Is there budget/concurrency room?
3. On approval, the orchestrator emits `agent.assigned` and creates the task
   under the delegator's task (decomposition tree).
4. Delegation is auditable: the chain delegator → delegatee → outcome is fully
   reconstructable from events.

---

## 9. Failure handling (agent level)

| Failure | Handling |
|---|---|
| Agent step times out | Orchestrator retries with exponential backoff (configurable, capped). |
| Agent returns malformed output | Structured-output validation fails → `execution.failed` → correction or retry. |
| Agent exceeds budget | `mission`/task marked BLOCKED with `budget_exceeded`; human decides. |
| Agent enters unrecoverable loop | Retry cap reached → `FAILED`; mission can reassign to another agent. |
| Agent unavailable (adapter down) | Assignment re-queued; other branches continue. |

An agent failure never destroys the mission: the orchestrator isolates the
failure to the task and continues independent branches (document 08).
