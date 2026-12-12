# 05 — Event Contracts

> Status: Architecture specification (v1.0)

Event schemas, naming, payloads, correlation, versioning and lifecycle rules.
The frontend renders **only** these real backend events. Fabricated activity is
forbidden.

---

## 1. Naming conventions

Event type: `{aggregate}.{action_past_tense}` — lowercase, snake_case, always
past tense, describing a fact that has already happened.

- `aggregate` = the primary entity the event is about (`mission`, `agent`,
  `evidence`, `execution`, `verification`, `approval`, `decision`, `memory`).
- `action` = a verb in past tense (`created`, `assigned`, `granted`, `rejected`).

Examples: `mission.created`, `agent.assigned`, `evidence.discovered`,
`execution.authorization.granted`, `verification.rejected`.

Reserved sub-domain prefix `agent.*` covers agent reasoning/collaboration
events (`agent.proposal.submitted`, `agent.objection.raised`,
`agent.proposal.revised`, `agent.delegation.created`, `agent.evaluation.completed`).

---

## 2. Event envelope (common schema)

Every event carries the same envelope. Versioned per **type**.

```json
{
  "id": "uuid",                       // event id, also idempotency key
  "type": "agent.assigned",
  "version": 1,
  "occurred_at": "2026-12-12T10:00:00Z",
  "correlation_id": "mission-uuid",   // groups events of one mission
  "causation_id": "command-or-event-uuid",
  "actor": { "type": "user", "id": "uuid" },
  "aggregate": { "type": "agent_assignment", "id": "uuid", "version": 3 },
  "payload": { }
}
```

Field rules:
- `id` is globally unique and used for idempotent deduplication.
- `aggregate.version` is monotonically increasing per `(aggregate.type, aggregate.id)`.
- `causation_id` links to the event or command that triggered this one (traceability).
- `actor.type` is `user | agent | system`.

---

## 3. Canonical event list (first release)

| Type | Emitted when | Key payload fields |
|---|---|---|
| `mission.created` | mission persisted | `{mission_id, title, raw_intention}` |
| `mission.objective.interpreted` | UNDERSTANDING completes | `{objective, ambiguities}` |
| `mission.context.collected` | context set gathered | `{context_items}` |
| `mission.planned` | task graph produced | `{task_count, root_task_ids}` |
| `mission.task.created` | a task is created | `{task_id, parent_task_id, title}` |
| `mission.status.changed` | state transition | `{from, to, reason}` |
| `mission.blocked` | mission blocked | `{reason, blocking_task_ids}` |
| `mission.completed` | verified complete | `{summary, verified_task_count}` |
| `mission.failed` | terminal failure | `{reason}` |
| `mission.cancelled` | user cancelled | `{reason}` |
| `agent.registered` | agent definition created | `{agent_id, specialization, capabilities}` |
| `agent.assigned` | agent assigned to a task | `{agent_id, assignment_id, task_id}` |
| `agent.state.changed` | agent state transition | `{agent_id, from, to}` |
| `agent.investigation.started` | agent begins research | `{agent_id, task_id, query}` |
| `agent.message.sent` | inter-agent/user message | `{sender, recipient, kind, message_id}` |
| `agent.proposal.submitted` | proposal raised | `{proposal_id, task_id, author_agent_id}` |
| `agent.proposal.revised` | proposal revision | `{proposal_id, supersedes_id}` |
| `agent.objection.raised` | objection to a proposal | `{proposal_id, objection_id, author_agent_id}` |
| `agent.evaluation.completed` | independent evaluation | `{proposal_id, verdict, evaluator_agent_id}` |
| `agent.delegation.created` | agent delegates subtask | `{delegator_agent_id, delegatee_agent_id, task_id}` |
| `evidence.discovered` | evidence recorded | `{evidence_id, kind, source}` |
| `execution.proposed` | agent proposes an action | `{execution_id, action_class, action_summary}` |
| `execution.authorization.requested` | approval needed | `{execution_id, approval_id, action_class}` |
| `execution.authorization.granted` | human approved | `{execution_id, approval_id, decided_by_user_id}` |
| `execution.authorization.denied` | human rejected | `{execution_id, approval_id, decided_by_user_id}` |
| `execution.started` | action began | `{execution_id, tool}` |
| `execution.completed` | action finished | `{execution_id, result_summary}` |
| `execution.failed` | action errored | `{execution_id, error}` |
| `verification.requested` | verification scheduled | `{verification_id, execution_id}` |
| `verification.passed` | output validated | `{verification_id, evidence_ids}` |
| `verification.rejected` | output failed checks | `{verification_id, findings}` |
| `decision.recorded` | decision persisted | `{decision_id, decided_by, decision}` |
| `approval.requested` | (alias/companion) approval raised | `{approval_id, action_class}` |
| `approval.granted` | approval granted | `{approval_id, decided_by_user_id}` |
| `approval.rejected` | approval rejected | `{approval_id, decided_by_user_id}` |
| `memory.record.created` | memory written | `{memory_id, kind, confidence}` |
| `memory.record.corrected` | correction written | `{memory_id, supersedes_id}` |
| `memory.record.deleted` | record removed | `{memory_id}` |

> Note: `approval.*` and `execution.authorization.*` describe the same domain
> fact from two aggregate viewpoints. The source of truth is the `approval`
> aggregate; `execution.authorization.*` is emitted so the execution stream is
> self-contained for consumers that subscribe only to execution events. In the
> first release we emit **both** but mark `execution.authorization.*` as derived.

---

## 4. Payload examples

### mission.planned (v1)
```json
{
  "id": "c2b1…", "type": "mission.planned", "version": 1,
  "occurred_at": "2026-12-12T10:05:00Z",
  "correlation_id": "m1…", "causation_id": "cmd-plan-…",
  "actor": { "type": "agent", "id": "ag-planner" },
  "aggregate": { "type": "mission", "id": "m1…", "version": 4 },
  "payload": {
    "task_count": 6,
    "root_task_ids": ["t1", "t2"],
    "max_depth": 3,
    "dependencies": [{"task_id": "t3", "depends_on": ["t1"]}]
  }
}
```

### verification.rejected (v1)
```json
{
  "id": "…", "type": "verification.rejected", "version": 1,
  "correlation_id": "m1…", "causation_id": "ev-verify-…",
  "actor": { "type": "agent", "id": "ag-verifier" },
  "aggregate": { "type": "verification", "id": "v9…", "version": 2 },
  "payload": {
    "verification_id": "v9…",
    "execution_id": "e7…",
    "findings": [
      { "criterion": "covers all sources", "result": "fail",
        "detail": "source X omitted", "evidence_ids": ["ev…"] }
    ],
    "correction_required": true
  }
}
```

---

## 5. Schema versioning

- Every event type has an independent integer `version` starting at 1.
- **Backward-compatible changes** (adding optional fields) do not bump the major
  version; they are documented in the type's changelog.
- **Breaking changes** (renaming/removing/re-typing fields, changing semantics)
  introduce a new version. Producers may emit the new version; consumers must
  handle both during a transition window.
- Consumers **must ignore unknown fields** (forward compatibility).
- A registry (a versioned JSON Schema directory checked into the repo) is the
  canonical source; the database does not store schemas.

---

## 6. Persistence, ordering and correlation

- Events are appended to the `events` table in the **same transaction** as the
  state change they describe (atomicity). An outbox row is written in the same
  transaction (transactional outbox).
- **Global ordering:** `seq` (bigserial) provides a total order.
- **Per-aggregate ordering:** `(aggregate.type, aggregate.id, aggregate.version)`
  is unique; producers must increment `aggregate.version` atomically. A duplicate
  version raises a conflict → the producer is stale and must re-read.
- **Correlation:** `correlation_id` is the mission id for all mission-scoped
  events, enabling per-mission replay and the per-mission SSE channel.

---

## 7. Idempotency

- **Event idempotency:** each event's `id` is generated once and stored; a
  duplicate `id` is ignored (unique constraint). Producers may safely retry
  appends.
- **Command idempotency:** mutating API commands accept an `Idempotency-Key`
  header; the backend stores the key with the first result and replays the same
  result on retry (see document 06).
- **Consumer idempotency:** consumers key their side-effects by event `id` and
  tolerate at-least-once delivery.

---

## 8. Replay and recovery

- **Projections:** any read model can be rebuilt by replaying events filtered by
  `correlation_id` (a mission) or `aggregate.type/id`, in `seq` order.
- **Orchestrator recovery:** the workflow engine rehydrates its state machine by
  replaying the mission's events (document 08). Events, not DB rows, are the
  durable record of *what happened*.
- **Replay contract:** consumers must be deterministic; side effects (SSE push,
  external calls) are gated behind "already-processed" checks keyed by event id.

---

## 9. Transactional consistency

- Command handler: validate → mutate state → append event(s) → write outbox,
  **all in one transaction**. Either everything commits or nothing does.
- The outbox poller then dispatches events to subscribers. This guarantees no
  event is observable without its state change and vice versa.
- Cross-module reactions are **eventual**: a reaction handler runs after commit.
  This is acceptable because reactions are idempotent and ordered.

---

## 10. Delivery to the frontend

- **Transport:** SSE. Two channels:
  1. `GET /api/v1/stream` — global (mission health, approvals, agent availability).
  2. `GET /api/v1/missions/{id}/stream` — per-mission (full detail).
- **Reconnection:** client sends `Last-Event-ID` (the last `seq` received); the
  server replays missed events from the log before streaming live ones.
- **Heartbeats:** server sends a comment heartbeat every ~15s to keep proxies
  alive and let the client detect dead connections.
- **Client handling:** each event invalidates the relevant TanStack Query cache
  and feeds the Agent Theatre state reducer (document 10). Unknown events are
  ignored gracefully (forward compatibility).

---

## 11. Auditability

- The event log is append-only and immutable to application roles. It is the
  audit trail: *who* (actor) *did what* (type) *to what* (aggregate) *when*
  (`occurred_at`) *and why* (`causation_id` → upstream decision/event).
- Auditors can reconstruct any mission's full history by replaying
  `correlation_id = mission` in `seq` order.
- Deletions are represented as events (e.g. `memory.record.deleted`), never as
  silent row removals that would break the audit chain.

---

## 12. Failure and retry semantics

- **At-least-once delivery** with idempotent consumers (section 7).
- Outbox poller retries with exponential backoff; a `dead` outbox row after N
  attempts raises an alarm and is inspectable.
- SSE drop is non-fatal: the client reconnects with `Last-Event-ID` and replays.
- Event append failures roll back the whole command transaction — a command
  either fully succeeds (state + event) or fully fails.
