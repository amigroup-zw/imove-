# 08 — Workflow Architecture

> Status: Architecture specification (v1.0)

Mission state machine, durable workflow execution, retries, recovery,
idempotency and human intervention. Owner: the **imove-owned Orchestration
Engine** (Temporal deliberately deferred — see document 03 §3.1 and ADR-004).

---

## 1. Mission state machine

```
                 ┌─────────── CANCELLED (user)
                 │
DRAFT ─▶ INTENTION_CAPTURED ─▶ UNDERSTANDING ─▶ PLANNING ─▶ READY
                                                              │
                                                              ▼
                    ┌──────────────────────▶ EXECUTING ◀──────┘
                    │                           │
                    │                 ┌─────────┴─────────┐
                    │                 ▼                   ▼
                    │            VERIFYING            BLOCKED
                    │                 │                   │
                    │           ┌─────┴─────┐             │ (unblock)
                    │           ▼           ▼             │
                    │        COMPLETED    FAILED ◀────────┘
                    │
                    └── (correction loops back into EXECUTING)
```

| State | Meaning | Exit conditions |
|---|---|---|
| `DRAFT` | intention captured, nothing scheduled | auto → `INTENTION_CAPTURED` |
| `INTENTION_CAPTURED` | raw objective stored | auto → `UNDERSTANDING` |
| `UNDERSTANDING` | interpreter + context collector run | → `PLANNING` |
| `PLANNING` | planner produces task graph | → `READY` (await user) |
| `READY` | plan present, awaiting user approval | user start → `EXECUTING` |
| `EXECUTING` | tasks dispatched and running | → `VERIFYING` (all done) / `BLOCKED` |
| `VERIFYING` | independent verification of outcomes | → `COMPLETED` / `FAILED` / back to `EXECUTING` |
| `COMPLETED` | all tasks verified | terminal |
| `BLOCKED` | dependency/approval/verification stall | unblock → `EXECUTING` |
| `FAILED` | terminal failure | terminal |
| `CANCELLED` | user cancelled | terminal |

**Rules:**
- Transitions are recorded as `mission.status.changed` events with `reason`.
- Only the Orchestration Engine transitions mission state; the API validates and
  rejects illegal transitions with `invalid_state_transition` (422).
- `COMPLETED` requires **every** non-optional task to have a `verification.passed`
  (or be a deliberately unverifiable `read_only` observation recorded as such).

---

## 2. Durable workflow execution (the orchestration engine)

The engine is a **durable state machine persisted in PostgreSQL**. There is no
in-memory workflow state that a crash could lose.

### 2.1 Core model

- **`workflow_runs`** — one row per active workflow (understand/plan/execute/
  verify/memory_sync), holding a serialised `state` (jsonb), `status`, `lease`.
- **Lease-based workers** — a worker claims a run by atomically setting
  `lease_owner` + `lease_until` (with `FOR UPDATE SKIP LOCKED`). Only the lease
  holder acts. Expired leases are re-acquirable by any worker → crash recovery.
- **`next_run_at`** — deferred/scheduled work (retries, timers) is a row with a
  future `next_run_at`; the worker polls due rows.

### 2.2 Execution loop

```
claim run (lease)
  → load state from workflow_runs + relevant events
  → determine next step(s)
  → for each step: dispatch to an agent adapter (via Tool Gateway)
  → append result events + new state in ONE transaction
  → release lease (or extend if long step)
```

Every agent call is a **step** whose outcome is an event. The engine rehydrates
its position by replaying events, so it never depends on process memory.

### 2.3 Concurrency and parallelism

- The engine supports **parallel execution of independent tasks** (tasks with no
  unresolved hard dependencies).
- Concurrency is bounded by a per-mission cap (configurable) to avoid runaway
  cost/load (cost-awareness requirement).
- Sequential dependencies are enforced via `task_dependencies` (hard edges).

---

## 3. Retries, timeouts and backoff

| Concern | Policy |
|---|---|
| Step timeout | per-capability timeout (e.g. LLM step 120s, web search 30s); on timeout the step fails. |
| Retry | exponential backoff with jitter, capped attempts (default 3) and max delay. |
| Retryable errors | transient (timeout, 429, adapter unavailable). |
| Non-retryable | validation failure, authorisation denial, determinism failures. |
| Budget | per-mission spend cap halts further agent calls with `budget_exceeded`. |

All retry state is durable (in `workflow_runs`), so a restart resumes the
correct attempt number.

---

## 4. Idempotency and recovery

- **Idempotent commands:** mutating commands carry `Idempotency-Key` (document 06).
- **Idempotent steps:** an agent step is keyed by a step id; replaying/retrying
  the same step does not double-execute (the orchestrator checks "has this step
  already completed?" before dispatching).
- **Crash recovery:** on restart, the worker re-acquires expired leases and
  re-drives runs from their persisted state and event history. In-flight work is
  resumed, not lost.
- **Replay safety:** the engine's reactions are deterministic; side effects are
  gated by "already-processed" checks keyed by event id (document 05 §8).

---

## 5. Verification loop (rejection → correction → re-verification)

1. `execution.completed` triggers `verification.requested`.
2. The Verification Engine selects criteria and runs the **independent verifier**
   (distinct agent or deterministic checks).
3. Outcome:
   - `verification.passed` → task `done`; mission may advance.
   - `verification.rejected` → findings recorded; orchestrator schedules
     **correction** (revise proposal/rerun execution) and **re-verification**.
4. Repeated rejection beyond a threshold → task `failed`, mission `BLOCKED`
   with a clear reason for the human.

An agent **cannot** mark its own work verified; the verifier is always distinct.

---

## 6. Human intervention

Human intervention must **never corrupt mission state**. All interventions go
through commands that the engine handles as state transitions:

| Intervention | Command | Effect |
|---|---|---|
| Approve plan | `POST /missions/{id}/start` | READY → EXECUTING |
| Grant/reject action | `POST /approvals/{id}/decide` | resumes/blocks an execution |
| Record a decision | `POST /missions/{id}/decisions` | durable `decision.recorded` |
| Pause / resume / cancel | `/pause` `/resume` `/cancel` | clean state transitions |
| Unblock | (via decision or approval) | BLOCKED → EXECUTING |

Because every intervention is a command that appends an event and drives the
state machine, there is no path for a human (or client) to directly mutate
mission state out of band. Approvals and decisions are recorded server-side and
bound to the authenticated user.

---

## 7. Cost awareness

- Each mission carries a **spend cap** (`missions.budget_minor`).
- The engine estimates and deducts step costs before dispatch; when the cap is
  reached, further agent work is suspended (`budget_exceeded`) until the human
  raises the cap or cancels.
- This is a first-class requirement learned from the hackathon (cost-aware
  autonomous execution) and is enforced by the orchestrator, not the agent.

---

## 8. Acceptance criteria (workflow)

- A mission can run end-to-end: create → understand → plan → (user start) →
  execute → verify → complete, with all transitions in the event log.
- Killing the worker mid-mission and restarting resumes the mission without
  losing progress or double-executing steps.
- Two independent tasks execute in parallel; a hard dependency correctly blocks
  its dependent.
- A rejected verification triggers correction and re-verification.
- A denied approval prevents execution; the execution never runs.
- Exceeding the budget suspends further agent work.
- No transition occurs without a corresponding `mission.status.changed` event.
