# 01 — Product Architecture

> Status: Architecture specification (v1.0)
> Owner: Principal Architect
> Scope: Product boundaries, capabilities, users, workflows and conceptual architecture.

---

## 1. Product definition

**imove** is a *Personal Intelligence and Orchestration Platform*. It transforms
human intentions into **verified outcomes** through **collaborative autonomous
agents**.

The core operating loop is:

```
INTENTION → UNDERSTANDING → PLANNING → COLLABORATION → EXECUTION → VERIFICATION → MEMORY → CONTINUOUS IMPROVEMENT
```

Every stage has a concrete technical implementation (defined in documents 02, 07
and 08). No stage is decorative: each produces durable, observable artefacts.

### What imove is not

| Not this | Because |
|---|---|
| A conventional task manager | imove does not merely store tasks; it reasons about them, decomposes them, delegates them and verifies their outcomes. |
| A generic chatbot | The primary interaction is a *mission* with lifecycle and evidence, not an open-ended conversation. |
| A basic project dashboard | The interface reconstructs real agent activity from real events, not static summaries. |
| A collection of disconnected assistants | Agents coordinate through a structured collaboration mechanism owned by the platform. |
| A visual simulation of agents pretending to collaborate | Every displayed state is backed by a durable event emitted by the backend. |

---

## 2. Users and actors

### Human users
- **Owner** — the single human principal in the first release. Creates missions,
  reviews plans, grants approvals, intervenes on blocked missions.
- **Approver** — a role that may be the same person; the only actor allowed to
  authorise irreversible, external, or financial actions. Enforced server-side.

### System actors
- **Orchestrator** — the imove-owned engine that owns mission state and assigns work.
- **Agents** — registered, specialised workers with capabilities and mandates.
- **Verifiers** — agents (or deterministic checks) that independently validate work.
- **Memory** — the subsystem that persists and retrieves context, facts and lessons.

### Non-users in the first release
- Team collaboration and multi-owner organisations are *modelled* in the data
  model (see document 04) but are **not** a first-release deliverable. This keeps
  the authorisation surface small while preserving a migration path.

---

## 3. Capability boundaries

### In scope (first release)
1. **Mission management** — create, interpret, plan, decompose, track, complete, fail.
2. **Agent orchestration** — registration, assignment, sequencing, retries, timeouts, lifecycle.
3. **Collaborative reasoning** — proposals, evidence, objections, revisions, independent evaluation, recorded disagreement.
4. **Permission & authority** — a server-enforced approval model for risky actions.
5. **Verification** — independent validation of outputs with evidence and rejection.
6. **Persistent memory** — facts, context, inference, claims; provenance, correction, deletion.
7. **Event-driven backbone** — durable, structured events driving state and the UI.
8. **Three interface experiences** — Mission Control, Agent Theatre, Mission Workspace.

### Out of scope (first release, modelled for later)
- Multi-user team collaboration with sharing.
- Horizontal scaling beyond a single deployable unit.
- Temporal-based workflow execution (see documents 03 and 08 for the rationale).
- WebSocket real-time transport (SSE is sufficient; see document 03).
- Paid third-party services of any kind.
- The **Dossier** hackathon application (separately scoped; see section 8).

---

## 4. Conceptual architecture

imove is a **modular monolith**: a single deployable backend composed of
well-separated modules that communicate through a durable event log and
in-process interfaces (not over a network). This delivers the discipline of
service boundaries without the operational cost of microservices.

```
                        ┌───────────────────────────────────────────────┐
                        │                    CLIENTS                     │
                        │   React + TypeScript web (Vite, TanStack)      │
                        └───────────────┬───────────────────────────────┘
                                        │ HTTP (REST)        │ SSE (events)
                        ┌───────────────▼─────────────────────▼─────────┐
                        │                 API LAYER (FastAPI)            │
                        │   Auth · Commands · Queries · Event streams     │
                        └──────┬────────────────────────────────────────┘
                               │ in-process module calls
        ┌──────────────────────┼───────────────────────────────────────────┐
        │                 INTELLIGENCE CORE (imove-owned)                    │
        │                                                                   │
        │  Identity   Mission   Agent      Orchestration   Collaboration    │
        │  & Auth     Mgmt      Registry   Engine          Reasoning        │
        │                                                                   │
        │  Authorization   Verification   Memory         Event Store/Bus    │
        │  (Approvals)     Engine         (Intel)       (outbox + SSE)      │
        └───────┬──────────────────────┬────────────────────────────────────┘
                │                      │
        ┌───────▼──────────┐   ┌───────▼──────────────┐
        │  PostgreSQL       │   │  Object storage       │
        │  (state + events  │   │  (artifacts, evidence,│
        │   + outbox)       │   │   generated docs)     │
        └──────────────────┘   └──────────────────────┘
                │
        ┌───────▼──────────────────────────────┐
        │  Agent Runtime Adapters (replaceable) │
        │   · PydanticAI adapter                 │
        │   · OpenCode ACP adapter (candidate)   │
        │   · HTTP adapter (future)              │
        └──────────────────────────────────────┘
```

**Design principle:** the Intelligence Core owns *what* gets done, *by whom*,
*whether it is authorised*, and *whether it is true*. The agent runtimes only
perform *how* an individual reasoning or execution step is computed — and they
are swappable behind a narrow adapter interface.

---

## 5. Core operating loop, stage by stage

| Stage | What happens | Technical implementation | Durable artefacts |
|---|---|---|---|
| **INTENTION** | User expresses an objective. | `POST /missions` → `mission.created`. | Mission record (DRAFT). |
| **UNDERSTANDING** | Objective is clarified and context collected. | Interpreter agent + context collector produce a structured objective and context set. | `mission.objective.interpreted`, `mission.context.collected`. |
| **PLANNING** | Objective decomposed into tasks with dependencies. | Planner agent emits a task graph; orchestrator persists it. | `mission.planned`, `mission.task.created`. |
| **COLLABORATION** | Agents propose, object, revise and evaluate. | Structured reasoning module mediates proposals/objections/evaluations. | `agent.proposal.submitted`, `agent.objection.raised`, `agent.proposal.revised`, `agent.evaluation.completed`. |
| **EXECUTION** | Authorised actions are carried out by agents. | Orchestrator issues assignments; adapter runs the step; approvals gate risky actions. | `agent.assigned`, `execution.proposed`, `execution.authorization.granted`, `execution.completed`. |
| **VERIFICATION** | Outputs are independently checked. | Verifier agent/deterministic checks validate against criteria. | `verification.passed` / `verification.rejected`. |
| **MEMORY** | Facts, decisions and lessons are persisted. | Memory module records provenance and confidence. | `memory.record.created` / `.corrected` / `.deleted`. |
| **IMPROVEMENT** | Lessons feed future planning. | Memory records are retrieved as context for later missions. | Retrieval during UNDERSTANDING/PLANNING. |

---

## 6. Action classification (core safety invariant)

imove distinguishes five classes of action, each with a distinct authority rule.
This classification is **enforced by the backend**, never by the agent or the
frontend. (Full model in document 09.)

| Class | Examples | Authority required |
|---|---|---|
| **Read-only** | Search, read a file, query a database. | Automatic (agent mandate). |
| **Reversible** | Create a draft file, create a local note. | Agent mandate; recorded, undoable. |
| **External communication** | Send email, post a message. | Human approval. |
| **Irreversible** | Delete data, overwrite a source, publish. | Human approval. |
| **Financial / sensitive** | Spend money, access credentials. | Human approval, multi-step. |

The invariant: **an action is never represented as *completed* without an
*execution.completed* event, and never represented as *done* without a
*verification.passed* event (where verification applies).**

---

## 7. User workflows (first release)

### W1 — Create and run a mission
1. User writes an intention → mission created (DRAFT).
2. Orchestrator triggers UNDERSTANDING → objective + context recorded.
3. Orchestrator triggers PLANNING → task graph recorded.
4. User reviews the plan → approves start (READY → EXECUTING).
5. Agents execute tasks; risky actions surface as pending approvals.
6. Verifier checks outcomes; rejected work triggers correction.
7. Mission reaches COMPLETED, BLOCKED or FAILED.

### W2 — Approve a risky action
1. An agent proposes a risky execution → `execution.proposed` + `approval.requested`.
2. Mission Control shows a pending approval with context and risk class.
3. User approves/rejects in the UI; the decision is recorded server-side.
4. Approved → execution proceeds; rejected → `execution.authorization.denied`.

### W3 — Intervene on a blocked mission
1. Mission becomes BLOCKED (dependency or failed verification).
2. User inspects evidence and history in Mission Workspace.
3. User supplies a decision or correction → mission unblocks and resumes.

---

## 8. Dark Factory Hackathon relationship

Two distinct systems, one shared engineering foundation:

1. **imove** — this long-term product.
2. **Dossier** — the dedicated company-intelligence application built for the
   hackathon. Separately scoped; not merged into imove.

**BAND Desktop** is the coding-agent factory used for the hackathon. We do **not**
assume BAND exposes an integration API unless its documentation confirms it.

The imove architecture is designed so the hackathon's requirements can be
*learned from* — autonomous execution, multi-agent collaboration, independent
verification, research provenance, cost awareness, failure recovery and
observable agent activity — because these are first-class imove capabilities.
Dossier may reuse imove modules as a library, but the Dossier product remains a
separate codebase and product.

---

## 9. Open questions and assumptions

| # | Assumption / question | Status |
|---|---|---|
| A1 | Single human owner in the first release; organisations modelled but unused. | Assumed. |
| A2 | Agents are LLM-backed but may include deterministic tool-backed agents. | Assumed. |
| A3 | OpenCode ACP's exact capabilities are unverified; it is a candidate adapter only. | To verify at implementation. |
| A4 | PydanticAI's API surface may change; it is isolated behind an adapter. | To verify at implementation. |
| A5 | The exact LLM provider(s) for agents are a deployment-time decision, not an architecture decision. | Deferred to deployment. |
| A6 | "Financial/sensitive" actions are modelled but not triggered against real payment rails in the first release. | Assumed. |
