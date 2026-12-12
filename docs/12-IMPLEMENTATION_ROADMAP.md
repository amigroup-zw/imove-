# 12 — Implementation Roadmap

> Status: Architecture specification (v1.0)

Ordered implementation phases, dependencies, acceptance criteria, testing
strategy and milestones. Phases are **incrementally deliverable and
independently testable** — no phase depends on a later one to be credible.

---

## Phase 0 — Foundation (repo, tooling, data, event backbone)

**Goal:** a running, reproducible skeleton with contracts in place.

| Work | Detail |
|---|---|
| Repo layout | `apps/web`, `apps/backend`, `packages/shared` (OpenAPI/JSON-Schema), `docs/` |
| Dev env | `docker-compose.yml` (postgres, minio), `.env.example` |
| Backend skeleton | FastAPI app, config, Alembic, health endpoints |
| Frontend skeleton | Vite + React + TS + TanStack Router/Query + Tailwind + shadcn/ui theme |
| DB | all tables from document 04 (migration 0001) |
| Event backbone | `EventStore` (append + outbox), event envelope + registry, SSE `/stream` + `/missions/{id}/stream` with `Last-Event-ID` replay |
| Contracts | generated OpenAPI committed; event JSON-Schema committed; CI drift check |

**Acceptance criteria:**
- `docker compose up` boots all services; migrations apply cleanly.
- A test can append an event and receive it over the SSE stream; reconnecting
  with `Last-Event-ID` replays missed events.
- CI passes lint/typecheck/tests and fails on OpenAPI drift.

---

## Phase 1 — Identity, missions, tasks, agents (read/write core)

**Goal:** users can create and inspect missions; agents exist as data.

| Work | Detail |
|---|---|
| Identity | login/logout/me, sessions, roles |
| Missions | create/list/get, mission state machine (DRAFT→…→READY), status transitions |
| Tasks | task graph CRUD + dependencies |
| Agents | agent registry + capabilities + assignments (state persisted) |
| Approvals | approval create + decide (server-side decision binding) |

**Acceptance criteria:**
- A user can create a mission and see `mission.created` and `mission.status.changed` in history.
- Illegal state transitions are rejected (422) and logged.
- Approval decision is bound to the authenticated user; a forged `decided_by` is ignored.
- Cross-org access returns 404.

---

## Phase 2 — Orchestration engine + single-agent execution

**Goal:** the durable engine drives real (deterministic, then LLM) agent steps.

| Work | Detail |
|---|---|
| Engine | `workflow_runs`, lease-based workers, `FOR UPDATE SKIP LOCKED`, retries/backoff/timeouts |
| Adapters | `AgentRuntimeAdapter` + `DeterministicAdapter` + `PydanticAIAgentAdapter` (pinned) |
| Tool Gateway | capability allow-list + action classification |
| Execution flow | assignment → `execution.proposed`/`started`/`completed`/`failed` |

**Acceptance criteria:**
- A deterministic scripted mission runs end-to-end from EXECUTING to COMPLETED with correct events.
- Killing the worker mid-mission and restarting resumes without double-executing a step.
- Independent tasks run in parallel; hard dependencies block their dependents.
- A step timeout retries with backoff; after the cap it fails cleanly.

---

## Phase 3 — Verification + approvals enforcement

**Goal:** outcomes are independently verified; risky actions are gated.

| Work | Detail |
|---|---|
| Verification Engine | criteria selection, independent verifier, pass/reject, correction + re-verification |
| Approval gate | risky executions require `approval.requested`; grant/deny drives resumption |

**Acceptance criteria:**
- A fabricated result is `verification.rejected`; correction is scheduled and re-verified.
- An agent cannot verify its own work (enforced + tested).
- A denied approval prevents execution; no side effect occurs.
- `verification.passed` is required before a task is `done`.

---

## Phase 4 — Collaborative reasoning

**Goal:** genuine structured collaboration (proposals/objections/evaluations).

| Work | Detail |
|---|---|
| Reasoning module | proposals, objections (evidence-bound), revisions, independent evaluation |
| Delegation | `agent.delegation.created` → orchestrator-validated assignment |
| Messages | structured inter-agent/user messages |

**Acceptance criteria:**
- A proposal without evidence is marked unverified.
- An objection without evidence is downgraded to opinion.
- Disagreement remains open until a `decision.recorded` closes it; no fabricated consensus.
- Evaluator is never the proposal author (enforced + tested).

---

## Phase 5 — Memory

**Goal:** persistent intelligence with provenance and correction.

| Work | Detail |
|---|---|
| Memory module | facts/context/inference/claims/lessons; confidence; provenance; correction chain; deletion |
| Retrieval | memory surfaced during UNDERSTANDING/PLANNING |

**Acceptance criteria:**
- A fact is stored with provenance; a correction supersedes (never overwrites) the original.
- Deletion marks the record deleted and removes it from search.
- A later mission retrieves relevant prior facts/lessons.

---

## Phase 6 — UI: Mission Control, Mission Workspace, Agent Theatre

**Goal:** the three experiences, truthfully driven by events.

| Work | Detail |
|---|---|
| Mission Control | overview zones wired to real state/events |
| Mission Workspace | full detail view (objective→verification) |
| Agent Theatre | React Flow graph + event-driven agent-state reducer (document 10 §4) |

**Acceptance criteria:**
- Theatre renders zero fabricated activity (deterministic replay test).
- SSE reconnect reconstructs identical state.
- Pending approvals are visible and block execution visually.

---

## Phase 7 — Hardening (observability, budgets, threat mitigation)

**Goal:** production readiness within the first-release scope.

| Work | Detail |
|---|---|
| Cost awareness | per-mission budget cap enforcement + display |
| Observability | structured logs, metrics, `/healthz`, `/readyz` |
| Security | rate limits, tool isolation hardening, secret hygiene, audit view |
| Deployment | production Compose + nginx (SSE passthrough), backup runbook |

**Acceptance criteria:**
- Budget cap halts agent work with `budget_exceeded`.
- All security checklist items in document 09 §12 are enforced and tested.
- A rehearsed backup/restore passes.

---

## Phase 8 — Post-first-release / future (NOT in v1)

- OpenCode ACP adapter (verify against live docs + process).
- WebSockets if a real bidirectional requirement emerges.
- Temporal migration if workflow durability demands it (ADR-004).
- Redis if a measured cache/pub-sub requirement emerges (ADR-005).
- Multi-user team collaboration.
- Horizontal scaling of API replicas.

---

## Testing strategy

| Layer | Tooling | Scope |
|---|---|---|
| Unit | pytest | module logic, state machines, reducers, classification |
| Integration | pytest + testcontainers/Compose | EventStore, outbox, DB constraints, adapters |
| Contract | OpenAPI/JSON-Schema CI checks | API + event schemas |
| Frontend | Vitest + Testing Library | Agent Theatre reducer truthfulness, component states |
| E2E (critical path) | Playwright | create→run→verify mission; approval gate; reconnect |

**Testing principle:** the deterministic adapter lets the entire mission
lifecycle be tested without an LLM; LLM-backed tests are gated to a separate,
skippable suite.

---

## Milestones (incremental, each shippable)

1. **M0 — Foundation boots** (Phase 0): containerised skeleton + event backbone + SSE.
2. **M1 — Mission CRUD + agents as data** (Phase 1).
3. **M2 — Deterministic end-to-end mission** (Phase 2+3): scripted agents run and verify a mission.
4. **M3 — Collaboration + approvals** (Phase 4): proposals/objections/evaluations + human gate.
5. **M4 — Memory + full UI** (Phase 5+6): three experiences, event-driven Theatre.
6. **M5 — Hardened, deployable v1** (Phase 7).

Each milestone has its own acceptance criteria above and can be demonstrated
independently.
