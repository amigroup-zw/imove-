# imove — Architecture Specification

> **imove** is a Personal Intelligence and Orchestration Platform. It transforms
> human intentions into verified outcomes through collaborative autonomous agents.
>
> **Current state:** Architecture specification complete, and the core platform is
> implemented (Intelligence Core, event backbone, orchestration engine, agents,
> approvals, verification, reasoning, memory, and the three web experiences).

The core operating loop:

```
INTENTION → UNDERSTANDING → PLANNING → COLLABORATION → EXECUTION → VERIFICATION → MEMORY → CONTINUOUS IMPROVEMENT
```

---

## Documents

| # | Document | Purpose |
|---|---|---|
| 01 | [docs/01-PRODUCT_ARCHITECTURE.md](docs/01-PRODUCT_ARCHITECTURE.md) | Boundaries, capabilities, users, workflows, conceptual architecture |
| 02 | [docs/02-SYSTEM_ARCHITECTURE.md](docs/02-SYSTEM_ARCHITECTURE.md) | Components, responsibilities, boundaries, deployment topology |
| 03 | [docs/03-TECHNOLOGY_DECISIONS.md](docs/03-TECHNOLOGY_DECISIONS.md) | Stack evaluation, alternatives, trade-offs, final decisions |
| 04 | [docs/04-DATABASE_DESIGN.md](docs/04-DATABASE_DESIGN.md) | Entities, relationships, constraints, indexes, lifecycle |
| 05 | [docs/05-EVENT_CONTRACTS.md](docs/05-EVENT_CONTRACTS.md) | Event schemas, naming, versioning, replay, delivery |
| 06 | [docs/06-API_SPECIFICATION.md](docs/06-API_SPECIFICATION.md) | Endpoints, schemas, errors, authentication |
| 07 | [docs/07-AGENT_ARCHITECTURE.md](docs/07-AGENT_ARCHITECTURE.md) | Lifecycle, capabilities, mandates, communication, reasoning |
| 08 | [docs/08-WORKFLOW_ARCHITECTURE.md](docs/08-WORKFLOW_ARCHITECTURE.md) | Mission state machine, durable execution, retries, recovery |
| 09 | [docs/09-SECURITY_AND_TRUST.md](docs/09-SECURITY_AND_TRUST.md) | Threat model, permissions, approvals, isolation, audit |
| 10 | [docs/10-UX_ARCHITECTURE.md](docs/10-UX_ARCHITECTURE.md) | IA, journeys, screens, Agent Theatre event mapping |
| 11 | [docs/11-DEPLOYMENT_ARCHITECTURE.md](docs/11-DEPLOYMENT_ARCHITECTURE.md) | Dev, containers, prod, configuration, costs |
| 12 | [docs/12-IMPLEMENTATION_ROADMAP.md](docs/12-IMPLEMENTATION_ROADMAP.md) | Ordered phases, acceptance criteria, testing, milestones |
| 13 | [docs/13-ARCHITECTURE_DECISION_RECORDS.md](docs/13-ARCHITECTURE_DECISION_RECORDS.md) | Decisions and rejected alternatives |

---

## Summary of architectural decisions

- **Style:** modular monolith (single deployable unit, strictly bounded modules).
- **Frontend:** React + TypeScript + Vite + TanStack Router/Query + Tailwind +
  shadcn/ui; React Flow (gated) for graph views.
- **Backend:** Python + FastAPI + Pydantic v2.
- **Agent reasoning:** PydanticAI (pinned) **only** behind a replaceable
  `AgentRuntimeAdapter`; a deterministic adapter for tests/demos.
- **Coding execution:** OpenCode ACP is a *candidate* adapter (verified as
  JSON-RPC-over-stdio, ACP v1), not a v1 dependency.
- **Workflows:** imove-owned orchestration engine (durable state machine in
  Postgres). **Temporal deferred** (evidence: multi-service, ~2 GB+ self-host).
- **Data:** PostgreSQL (state + append-only event log + transactional outbox);
  S3-compatible object storage (MinIO in dev).
- **Deferred (not v1):** Redis, message brokers, WebSockets, Kubernetes, Temporal.
- **Realtime:** SSE with `Last-Event-ID` replay.
- **Trust model:** backend-enforced action classification, server-side approvals,
  and independent verification — never agent/client claims.

---

## Independent architecture review

The following review questions (from the brief) are answered against the design,
with any weaknesses and the corresponding revision.

| # | Question | Answer | Weakness found → revision |
|---|---|---|---|
| R1 | Can imove manage multiple concurrent missions? | Yes — missions are independent aggregates; the orchestrator's lease model supports concurrent `workflow_runs`. | Concurrency must be budget-capped (per-mission) to avoid runaway cost — added to doc 08 §2.3/§7. |
| R2 | Can agents operate independently while coordinating? | Yes — parallel independent tasks; coordination via durable messages/proposals/delegation mediated by the orchestrator. | Coordination is orchestrator-mediated (no out-of-band side channels) to preserve auditability — doc 07 §5. |
| R3 | Can an agent fail without destroying the mission? | Yes — failures are task-scoped; independent branches continue (doc 07 §9). | None. |
| R4 | Can work resume after process interruption? | Yes — lease-based durable state in Postgres; replay rehydrates position (doc 08 §2/§4). | None. |
| R5 | Can every decision be traced to evidence? | Yes — decisions carry `evidence_ids`; proposals/objections must cite evidence (doc 07 §6). | Added "unsupported proposal/objection is downgraded" rule to close the loophole. |
| R6 | Can the system distinguish fact from inference? | Yes — memory records carry `kind` (fact/context/inference/claim/lesson) + confidence + provenance (doc 04 §9). | None. |
| R7 | Can a human intervene without corrupting mission state? | Yes — interventions are commands that drive the state machine; no out-of-band state writes (doc 08 §6). | None. |
| R8 | Can we replace an agent runtime without rewriting orchestration? | Yes — `AgentRuntimeAdapter` isolates runtimes; orchestration is adapter-agnostic (doc 07 §7). | None. |
| R9 | Can the interface reconstruct actual activity? | Yes — Agent Theatre state is reduced from real events only (doc 10 §4). | None. |
| R10 | Can we scale without premature microservices? | Yes — modules have service-grade boundaries; API and worker can scale horizontally later (doc 02 §1, doc 11 §3). | None. |
| R11 | Can the platform support future integrations/agent types? | Yes — adapters + capability registry + Tool Gateway allow new agent types/tools. | None. |
| R12 | Can it support a credible autonomous end-to-end demo? | Yes — the deterministic adapter scripts a full mission (create→verify) with truthful events (Phase 2/3). | None. |

**Overall verdict:** the design is internally consistent, evidence-grounded on the
contested stack choices, and deliberately minimal. The principal residual risks
are (1) PydanticAI's v2 API surface (mitigated by adapter isolation + pinning)
and (2) unverified OpenCode ACP details (mitigated by keeping it out of v1).

---

## Unresolved decisions

1. **U1** — Which LLM provider/model(s) for agents (deployment-time, not architecture).
2. **U2** — Whether OpenCode ACP is viable for coding steps (verify against live docs).
3. **U3** — Managed vs self-hosted Postgres in production (cost/convenience).
4. **U4** — Whether memory retrieval needs a search index (pgvector/tsvector) at Phase 5.

---

## Recommended first implementation milestone

**M0 — Foundation boots** (Roadmap Phase 0): containerised skeleton
(Postgres + MinIO), FastAPI + Vite apps, full DB schema (migration 0001), the
**event backbone** (EventStore + outbox + SSE with `Last-Event-ID` replay), and
committed OpenAPI/event-schema contracts with CI drift checks.

This milestone is the foundation every other phase builds on and can be
demonstrated independently (append an event → see it stream → reconnect →
replay). It establishes the "no fabricated activity" contract before any agent
code exists.

---

## Implementation status

Implemented and verified (typecheck/tests pass):

| Layer | What's built |
|---|---|
| Backend | FastAPI app; 24-table schema (Alembic + idempotent bootstrap); event backbone (append-only store + transactional outbox + SSE replay); auth (Argon2id + opaque sessions); missions CRUD + lifecycle (`plan`/`start`/`pause`/`resume`/`cancel`); agent registry; approvals (server-side authority); reasoning (proposals/objections/evaluations/decisions); memory (provenance/correction/deletion). |
| Orchestration | Durable lease-based engine (`FOR UPDATE SKIP LOCKED`); mission pipeline (understand → plan → execute → verify → complete) with approval gating, retry-on-verification-failure, and correction loops. |
| Agents | `AgentRuntimeAdapter` interface; deterministic adapter (full end-to-end); PydanticAI adapter (isolated, verified-at-deploy). |
| Frontend | Vite + React 19 + TanStack Router/Query + Tailwind v4 graphite/navy/orange theme; Mission Control, Mission Workspace, Agent Theatre (React Flow + event→state reducer), Approvals, Memory, Login. |
| Contracts | `packages/shared/openapi.json` (33 paths) + event-envelope JSON Schema. |

**Tests:** backend `pytest` (24 passed; 6 Postgres-gated integration tests run in
Docker), frontend `vitest` (reducer truthfulness) + `tsc` typecheck.

**Run it** (requires Docker):

```
docker compose up
```

Backend `:8000`, web `:5173`. Demo login `demo@imove.local` / `imove-demo`
(auto-seeded with 8 deterministic agents).
