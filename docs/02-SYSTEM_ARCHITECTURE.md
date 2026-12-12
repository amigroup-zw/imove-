# 02 — System Architecture

> Status: Architecture specification (v1.0)

This document defines system components, their responsibilities, boundaries,
dependencies, interactions and deployment topology.

---

## 1. Architectural style

**Modular monolith** — a single deployable backend unit divided into modules with
explicit boundaries. Modules communicate:

1. **In-process** for synchronous commands and queries (direct function calls
   through narrow interfaces).
2. **Through the durable event log** for asynchronous, cross-cutting state
   changes (e.g. an approval granted → orchestrator resumes an execution).

This is deliberately chosen over microservices: it avoids network
partitioning, distributed transactions and duplicated infrastructure in the
first release, while preserving clear boundaries that can be split later if
scale demands it. (See document 13, ADR-002.)

---

## 2. Component map

### 2.1 Clients

| Component | Responsibility | Tech |
|---|---|---|
| Web application | All three experiences (Mission Control, Agent Theatre, Mission Workspace); authentication; approvals. | React, TypeScript, Vite, TanStack Router/Query, Tailwind, shadcn/ui, React Flow. |
| SSE client | Subscribes to live event streams per mission and globally. | Native `EventSource`. |

### 2.2 API layer

| Component | Responsibility |
|---|---|
| Auth & session middleware | Verifies session tokens; attaches principal (user/org/roles). |
| Command endpoints | Mutations: create mission, approve execution, record decision. |
| Query endpoints | Reads: mission list, task graph, evidence, history. |
| Event stream endpoints | SSE channels that replay recent events and stream new ones. |

### 2.3 Intelligence Core modules (all imove-owned)

| Module | Responsibility | Owns |
|---|---|---|
| **Identity & Auth** | Users, sessions, roles, organisation membership. | `users`, `organizations`, `memberships`, `sessions`. |
| **Mission Management** | Objective interpretation, context collection, decomposition, dependency management, progress, state transitions, completion/failure conditions. | `missions`, `mission_tasks`, `task_dependencies`, mission state machine. |
| **Agent Registry** | Agent definitions, capabilities, specialisations, mandates. | `agents`, `agent_capabilities`. |
| **Orchestration Engine** | Durable workflows, assignment/delegation, sequencing, retries, timeouts, failure handling, lifecycle. | `workflow_runs`, `agent_assignments`, lease/retry logic. |
| **Collaborative Reasoning** | Structured proposals, evidence, objections, revisions, independent evaluation, consensus/disagreement. | `proposals`, `objections`, `evaluations`, reasoning rules. |
| **Authorization (Approvals)** | Permission model, action classification, server-side approval enforcement. | `approvals`, action classes, authority rules. |
| **Verification Engine** | Independent output validation, evidence recording, rejection and correction. | `verifications`, verification criteria and findings. |
| **Memory** | Persistent intelligence: facts, context, inference, claims; provenance, correction, deletion. | `memory_records`. |
| **Event Store / Bus** | Durable append-only events, outbox, ordering, replay, SSE fan-out. | `events`, `outbox`. |
| **Artifact Store** | Object storage interface for generated documents and evidence. | `artifacts`, object-storage adapter. |

### 2.4 External / replaceable components

| Component | Responsibility | Boundary |
|---|---|---|
| Agent Runtime Adapters | Execute individual reasoning/execution steps. | Behind `AgentRuntimeAdapter` interface. |
| PostgreSQL | Primary database: state, event log, outbox. | Single source of truth. |
| Object storage | Artifacts and evidence files (S3-compatible). | Behind `ObjectStore` interface. |

---

## 3. Component responsibilities and boundaries

### 3.1 Boundary rules (enforced in code and review)

1. **Only the Orchestration Engine** may transition mission/agent state.
2. **Only the Authorization module** may grant or deny risky actions.
3. **Only the Verification Engine** may mark work as verified.
4. **Only the Event Store** may append to the event log; all modules emit events
   *through* it, never by direct DB writes to `events`.
5. **No module may read another module's tables directly.** Cross-module reads go
   through that module's query interface. (Pragmatic exception for read models
   assembled by the API layer, which may join across modules on read-only queries.)
6. **Agent runtimes never** receive database credentials, secret values, or the
   ability to self-approve. They receive only task inputs and tool access granted
   by the Tool Gateway.

### 3.2 The orchestration engine vs. agent runtime split

- **Orchestration Engine (imove-owned):** decides *what* runs, *when*, *in what
  order*, *with what retries*, and *whether it is authorised*. It is a durable
  state machine persisted in Postgres.
- **Agent Runtime Adapter:** executes *a single step* (one reasoning call or one
  tool execution) and returns a result. It has no authority, no long-term state,
  and is stateless between calls.

This split is what makes agent runtimes replaceable without rewriting
orchestration (review question R9, document 13).

---

## 4. Interactions

### 4.1 Command flow (create mission)

```
Client → POST /api/v1/missions
  → API → Mission Management.create()
     → Mission Management validates + persists mission (DRAFT)
     → Event Store.append("mission.created")  [same DB transaction]
     → returns mission
  → Outbox poller publishes event → SSE fan-out → clients update
  → Orchestration Engine reacts to "mission.created" → triggers UNDERSTANDING
```

### 4.2 Risky execution flow (approval gate)

```
Agent proposes risky action
  → Execution module emits "execution.proposed" + "approval.requested"
  → Authorization module holds the action in PENDING
  → SSE → Mission Control shows pending approval
  → Client POST /approvals/{id}/decide (server validates the approver)
  → Authorization emits "execution.authorization.granted" (or denied)
  → Orchestration Engine resumes the execution only on granted
```

### 4.3 Verification flow

```
Execution module emits "execution.completed"
  → Verification Engine selects criteria, runs independent checks
  → emits "verification.passed" (with evidence) or "verification.rejected"
  → On reject → Orchestration Engine schedules correction + re-verification
```

### 4.4 Event delivery

```
Any module → EventStore.append(event)
   [transaction: event + outbox row committed atomically]
Outbox poller → reads pending rows → dispatches to subscribers
   Subscribers: SSE fan-out, reaction handlers (orchestrator, projections)
```

---

## 5. Deployment topology

### 5.1 Development

```
Docker Compose
 ├── postgres        (state + events + outbox)
 ├── minio           (S3-compatible object storage)
 ├── backend         (FastAPI, uvicorn, single process)
 └── web             (Vite dev server, or static build served by nginx)
```

### 5.2 Production (first release)

A single backend container (or a small set of replicas for the API) plus
PostgreSQL and object storage. No message broker, no Redis, no Temporal, no
Kubernetes. This is deliberately minimal and affordable.

```
Client → (TLS) → API (FastAPI) → PostgreSQL
                          └──→ Object storage (S3-compatible)
Background worker (same codebase, separate process) → runs orchestration/verification loops
```

The background worker runs the **Orchestration Engine** and **Verification
Engine** loops with lease-based concurrency so it can be scaled or restarted
without losing in-flight work (durability via Postgres, see document 08).

### 5.3 Why a separate worker process?

The API process serves requests with low latency. Long-running orchestration
(agent calls, retries, verification) must not block request handling and must
survive API restarts. A worker process in the same codebase gives process
isolation with zero additional infrastructure.

---

## 6. Failure and reliability model

| Failure | Handling |
|---|---|
| Agent call times out | Orchestrator retries with backoff; after N attempts marks task failed; mission can continue other branches. |
| Agent returns invalid output | Verification rejects; correction scheduled; agent never self-certifies. |
| Process crash mid-workflow | Workflow state and lease are in Postgres; on restart another worker re-acquires expired leases and resumes. |
| Event publish fails | Outbox keeps the event; poller retries; at-least-once delivery with idempotent consumers. |
| DB unavailable | API returns 503; worker pauses leases; no state loss (state is durable). |
| Object store unavailable | Artifacts degrade gracefully; mission may become BLOCKED with clear reason. |

---

## 7. Observability

- **Structured logging** — every module emits JSON logs with `correlation_id`
  (mission id) so a mission's full history can be traced.
- **Metrics** — counters/gauges for mission states, agent states, queue depth,
  retry counts, verification pass/reject rates, lease acquisition latency.
- **Tracing** — `correlation_id` propagated through API, worker and agent
  runtime calls; in the first release this is log-based, not a distributed
  tracing system.
- **The event log itself** is the primary audit and diagnostic surface.

---

## 8. Explicit non-goals (first release)

- No microservices, service mesh, or Kubernetes.
- No message broker (Kafka/RabbitMQ) — Postgres outbox suffices.
- No Redis — no requirement yet justifies it (see document 03).
- No WebSockets — SSE covers unidirectional live updates.
- No Temporal — imove-owned orchestration suffices (see documents 03, 08).
- No multi-region deployment.
