# 04 — Database Design

> Status: Architecture specification (v1.0)

Entities, relationships, constraints, indexes, migrations and data lifecycle.
Primary database: **PostgreSQL 16+**. Migrations: **Alembic**.

Conventions:
- Primary keys are `UUID` (v7 where ordering matters) except where noted.
- Timestamps are `timestamptz` (UTC).
- Money is never stored as float; use `numeric(19,4)` or integer minor units.
- Enums are Postgres enum types OR `text` with a check constraint. Prefer
  `text` + check constraint for states that evolve, to avoid `ALTER TYPE`
  friction; use native enums only where the set is closed and stable.
- Every table carries `created_at timestamptz not null default now()`.

---

## 1. Identity

### users
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| email | text unique not null | login identity |
| name | text | display name |
| password_hash | text null | null for future SSO-only accounts |
| created_at | timestamptz | |

### organizations
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| name | text not null | |
| slug | text unique not null | |
| created_at | timestamptz | |

### memberships
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| org_id | uuid FK → organizations | |
| user_id | uuid FK → users | |
| role | text check (owner, approver, member) | server-enforced roles |
| created_at | timestamptz | |

Unique `(org_id, user_id)`.

### sessions
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users | |
| token_hash | text unique | hash of opaque session token |
| expires_at | timestamptz | |
| created_at, revoked_at | timestamptz | |

---

## 2. Missions

### missions
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | also the event `correlation_id` |
| org_id | uuid FK → organizations | |
| title | text not null | |
| objective | text | structured objective (interpreted) |
| raw_intention | text not null | the original user wording, immutable |
| status | text check | see state machine (doc 08) |
| plan_json | jsonb null | task graph summary (denormalised for reads) |
| budget_minor | bigint null | spend cap (cost awareness) |
| version | int not null default 1 | optimistic concurrency |
| created_by | uuid FK → users | |
| created_at, updated_at | timestamptz | |

Indexes: `(org_id, created_at desc)`, `(status)`.

### mission_tasks
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| mission_id | uuid FK → missions | |
| parent_task_id | uuid FK → mission_tasks null | decomposition tree |
| title | text not null | |
| description | text | |
| status | text check (pending, ready, in_progress, blocked, done, failed, cancelled) | |
| order | int | sibling ordering |
| created_at, updated_at | timestamptz | |

Indexes: `(mission_id)`, `(parent_task_id)`.

### task_dependencies
| Column | Type | Notes |
|---|---|---|
| task_id | uuid FK → mission_tasks | |
| depends_on_task_id | uuid FK → mission_tasks | |
| kind | text check (hard, soft) | hard = blocking |

PK `(task_id, depends_on_task_id)`; check `task_id <> depends_on_task_id`.

---

## 3. Agents

### agents (registered definitions)
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| name | text not null | |
| specialization | text not null | e.g. `planner`, `researcher`, `verifier` |
| description | text | |
| mandate | text | what this agent may do (policy text) |
| runtime_adapter | text not null | `deterministic`, `pydanticai`, `opencode_acp` |
| config | jsonb | adapter-specific config (no secrets) |
| status | text check (registered, enabled, disabled) | |
| created_at | timestamptz | |

### agent_capabilities
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| agent_id | uuid FK → agents | |
| capability | text not null | e.g. `web_search`, `write_file`, `shell` |
| constraints | jsonb | allow-list, resource limits |
| created_at | timestamptz | |

Unique `(agent_id, capability)`.

### agent_assignments (runtime presence on a mission)
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| mission_id | uuid FK → missions | |
| agent_id | uuid FK → agents | |
| task_id | uuid FK → mission_tasks null | |
| state | text check | IDLE, ASSIGNED, INVESTIGATING, REASONING, DEBATING, EXECUTING, WAITING, VERIFYING, COMPLETED, BLOCKED, FAILED |
| current_activity | text | human-readable, derived from state |
| created_at, updated_at | timestamptz | |

Indexes: `(mission_id)`, `(agent_id)`, `(state)`.

---

## 4. Event store and outbox

### events (append-only)
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | event id (idempotency key) |
| seq | bigserial unique | global ordering |
| type | text not null | `domain.entity.action_past` |
| version | int not null | event schema version |
| aggregate_type | text not null | e.g. `mission`, `execution` |
| aggregate_id | uuid not null | |
| aggregate_version | int not null | per-aggregate ordering |
| correlation_id | uuid not null | = mission id (or org id for global events) |
| causation_id | uuid null | id of the event/command that caused this |
| actor_type | text check (user, agent, system) | |
| actor_id | uuid null | |
| payload | jsonb not null | event-specific body |
| occurred_at | timestamptz not null | |

Constraints/indexes:
- Unique `(id)`.
- Unique `(aggregate_type, aggregate_id, aggregate_version)` — optimistic concurrency.
- Index `(correlation_id, seq)`, `(type)`, `(occurred_at)`.
- **Append-only:** no UPDATE/DELETE granted to application roles.

### outbox
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| event_id | uuid FK → events | |
| dispatched_at | timestamptz null | null = pending |
| attempts | int not null default 0 | |
| created_at | timestamptz | |

Index: `(dispatched_at)` for pending poll.

---

## 5. Collaboration

### messages
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| mission_id | uuid FK → missions | |
| sender_type | text check (user, agent, system) | |
| sender_id | uuid | |
| recipient_type, recipient_id | text/uuid null | null = broadcast to mission |
| kind | text check (note, question, reply, status) | |
| content | text not null | |
| refs | jsonb | references to proposals/evidence/tasks |
| created_at | timestamptz | |

Index: `(mission_id, created_at)`.

### proposals
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| mission_id | uuid FK → missions | |
| task_id | uuid FK → mission_tasks null | |
| author_agent_id | uuid FK → agents null | null if human |
| title, content | text | |
| status | text check (draft, proposed, under_review, accepted, rejected, superseded) | |
| supersedes_id | uuid FK → proposals null | |
| created_at, updated_at | timestamptz | |

Index: `(mission_id, status)`.

### objections
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| proposal_id | uuid FK → proposals | |
| author_agent_id | uuid FK → agents null | |
| content | text | the objection, with evidence refs |
| evidence_ids | uuid[] | references to evidence |
| status | text check (open, resolved, sustained, overruled) | |
| created_at | timestamptz | |

### evaluations
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| proposal_id | uuid FK → proposals | |
| evaluator_agent_id | uuid FK → agents | independent evaluator |
| verdict | text check (support, oppose, abstain) | |
| rationale | text | |
| evidence_ids | uuid[] | |
| created_at | timestamptz | |

---

## 6. Evidence and decisions

### evidence
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| mission_id | uuid FK → missions | |
| kind | text check (document, observation, result, source, citation) | |
| source | text | where it came from |
| content | text | inline content or summary |
| artifact_id | uuid FK → artifacts null | large content in object store |
| provenance | jsonb | how/when it was obtained |
| verification_status | text check (unverified, verified, refuted) | |
| created_by_agent_id | uuid FK → agents null | |
| created_at | timestamptz | |

Index: `(mission_id, kind)`.

### decisions
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| mission_id | uuid FK → missions | |
| proposal_id | uuid FK → proposals null | |
| decided_by | text check (user, agent, orchestrator) | |
| decision | text | |
| rationale | text | |
| evidence_ids | uuid[] | evidence backing the decision |
| created_at | timestamptz | |

---

## 7. Execution, approvals, verification

### executions
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| mission_id | uuid FK → missions | |
| task_id | uuid FK → mission_tasks null | |
| agent_assignment_id | uuid FK → agent_assignments | |
| action_class | text check (read_only, reversible, external_communication, irreversible, financial) | |
| action_summary | text | what the action is |
| status | text check (proposed, authorized, running, succeeded, failed, cancelled) | |
| tool | text | tool name / runtime step |
| input | jsonb | sanitised input |
| result | jsonb null | output (sanitised) |
| error | text null | |
| started_at, finished_at | timestamptz null | |
| created_at | timestamptz | |

Index: `(mission_id)`, `(status)`, `(action_class)`.

### approvals
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| mission_id | uuid FK → missions | |
| execution_id | uuid FK → executions | |
| action_class | text | mirrors execution |
| requested_by_agent_id | uuid FK → agents null | |
| status | text check (pending, granted, rejected, expired) | |
| requested_at | timestamptz | |
| decided_by_user_id | uuid FK → users null | **server-set**, never client-set |
| decided_at | timestamptz null | |
| rationale | text null | |

Index: `(mission_id, status)`.

### verifications
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| mission_id | uuid FK → missions | |
| execution_id | uuid FK → executions | |
| verifier_agent_id | uuid FK → agents | independent of the executing agent |
| criteria | jsonb | explicit requirements checked |
| status | text check (pending, passed, rejected) | |
| findings | jsonb | per-criterion result + evidence |
| evidence_ids | uuid[] | |
| created_at | timestamptz | |

Constraint: `verifier_agent_id <> executing agent` enforced in code (and via a
trigger check where feasible).

---

## 8. Artifacts

### artifacts
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| mission_id | uuid FK → missions | |
| kind | text check (document, image, code, report, archive, other) | |
| object_key | text not null | object-store key |
| mime_type | text | |
| size_bytes | bigint | |
| sha256 | text | content hash for integrity |
| created_by_agent_id | uuid FK → agents null | |
| created_at | timestamptz | |

Unique `(object_key)`.

---

## 9. Memory

### memory_records
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| org_id | uuid FK → organizations null | null = user-private |
| user_id | uuid FK → users null | |
| kind | text check (fact, context, inference, claim, lesson) | |
| content | text not null | |
| confidence | numeric(3,2) check 0–1 | |
| provenance | jsonb | source event ids / evidence ids |
| status | text check (active, corrected, superseded, deleted) | |
| supersedes_id | uuid FK → memory_records null | correction chain |
| created_at, updated_at | timestamptz | |

Indexes: `(org_id, kind)`, `(user_id, kind)`.

Lifecycle: records are never hard-updated; corrections insert a new row with
`supersedes_id` and mark the old row `superseded`. Deletion marks `deleted` and
removes content from search indexes (right-to-erasure).

---

## 10. Workflow durability

### workflow_runs
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| mission_id | uuid FK → missions | |
| kind | text | `understand`, `plan`, `execute`, `verify`, `memory_sync` |
| state | jsonb | serialised durable state machine |
| status | text check (running, waiting_approval, blocked, done, failed) | |
| lease_owner | text null | worker id holding the lease |
| lease_until | timestamptz null | |
| attempt | int not null default 0 | |
| next_run_at | timestamptz null | for delayed/retry scheduling |
| created_at, updated_at | timestamptz | |

Indexes: `(status, next_run_at)` for the worker's claim query; `(lease_until)`.

---

## 11. Migrations and data lifecycle

- **Migrations:** Alembic, linear, forward-only. Never edit applied migrations.
- **Event log retention:** events are retained indefinitely (audit). Archival to
  object storage is a future concern.
- **Soft deletes:** entities referenced by the event log use soft-delete status;
  events are never deleted.
- **PII erasure:** memory/decision content can be redacted per user request by
  marking records `deleted`; the event log's immutable payloads may require a
  redaction process (documented in document 09).
- **Backups:** nightly `pg_dump` plus PITR via WAL (document 11).

---

## 12. Denormalised read models

The API layer may assemble read models by joining across modules (read-only),
e.g. a "mission detail" view joining missions, tasks, assignments, evidence and
verifications. These are projections derived from the source of truth; they are
**never** treated as authoritative for state transitions. If query load grows,
materialised projections rebuilt from the event log are the next step
(document 08).
