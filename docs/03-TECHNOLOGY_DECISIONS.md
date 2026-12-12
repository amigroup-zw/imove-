# 03 — Technology Decisions

> Status: Architecture specification (v1.0)

This document critically evaluates the proposed stack. **No technology is
adopted merely because it is popular.** For each decision: suitability,
alternatives, trade-offs, integration risk, first-release necessity, and a final
recommendation.

---

## 1. Frontend

### 1.1 React + TypeScript + Vite — **Adopt (unchanged)**

- **Why suitable:** React is the de-facto standard for information-dense,
  stateful web UIs; TypeScript gives contract safety that aligns with the
  event-driven frontend; Vite provides fast development and a mature production
  build.
- **Alternatives:** Svelte (smaller runtime, fewer hiring pool), Solid (fine but
  smaller ecosystem), Next.js (SSR not needed for an authenticated app).
- **Trade-offs:** React's concurrent features are more than we need; fine.
- **Integration risk:** Low.
- **First release:** Yes.
- **Decision:** **React 18+ / TypeScript / Vite.** No Next.js — this is a
  client-side authenticated SPA; SSR adds a server we do not need.

### 1.2 TanStack Router — **Adopt**

- **Why suitable:** Type-safe routing (route params and search params typed),
  nested routes, and layout support — directly useful for the three-experience
  navigation model.
- **Alternatives:** React Router (mature, but weaker type inference); manual
  routing (unnecessary).
- **Trade-offs:** Smaller ecosystem than React Router.
- **Integration risk:** Low; API is stable.
- **First release:** Yes.
- **Decision:** **TanStack Router.**

### 1.3 TanStack Query — **Adopt**

- **Why suitable:** Server-state caching, background refetch and invalidation
  map naturally onto "render real backend state and let SSE invalidate it."
  SSE events trigger `invalidateQueries` rather than mutating local state by hand.
- **Alternatives:** SWR (lighter, fewer features), hand-rolled fetch state.
- **Trade-offs:** Adds an abstraction; worth it for consistency.
- **Integration risk:** Low.
- **First release:** Yes.
- **Decision:** **TanStack Query** as the single server-state layer.

### 1.4 Tailwind CSS + shadcn/ui — **Adopt**

- **Why suitable:** Tailwind enables a precise, restrained design system
  (graphite/deep-navy/orange) without a heavy component library; shadcn/ui
  provides copy-into-repo components (not a runtime dependency) that we fully
  control, which suits a custom "engineering workstation" aesthetic.
- **Alternatives:** MUI/Ant (generic SaaS look, fights custom design), CSS
  modules (more boilerplate for a design system).
- **Trade-offs:** Tailwind utility density in markup; mitigated by component
  composition.
- **Integration risk:** Low.
- **First release:** Yes.
- **Decision:** **Tailwind + shadcn/ui**, themed to the imove visual direction.

### 1.5 React Flow (@xyflow/react) — **Adopt, gated**

- **Why suitable:** The Mission Workspace task graph and the Agent Theatre
  collaboration graph are genuine graph UIs; React Flow provides pan/zoom,
  custom nodes and edges out of the box.
- **Alternatives:** Custom SVG (full control, high cost), D3 (lower-level),
  no graph (weakens the product's distinctive value).
- **Trade-offs:** Bundle size and a learning curve; acceptable.
- **Integration risk:** Low. State must be derived from backend events, never
  authored client-side (see document 10).
- **First release:** Yes, but **only for Mission Workspace first**; Agent
  Theatre can ship with a list/detail layout initially if time is tight.
- **Decision:** **React Flow**, introduced after the core workspaces are stable.

---

## 2. Backend

### 2.1 Python + FastAPI — **Adopt (unchanged)**

- **Why suitable:** FastAPI is async-native with first-class Pydantic validation
  and **native SSE via `StreamingResponse`** — which our event delivery needs.
  Python is the natural host for the AI/agent ecosystem.
- **Alternatives:** Node/NestJS (would duplicate the TS stack but weakens the AI
  tooling), Go (great for throughput, weaker AI ecosystem).
- **Trade-offs:** Python's concurrency model (asyncio) requires discipline
  around blocking calls; use a dedicated thread/process for CPU-bound work.
- **Integration risk:** Low.
- **First release:** Yes.
- **Decision:** **FastAPI + uvicorn.**

### 2.2 Pydantic — **Adopt**

- **Why suitable:** v2 validation/serialisation for API schemas and event
  payloads; a single source of truth for contracts shared with the frontend via
  generated OpenAPI.
- **Alternatives:** dataclasses + manual validation (more error-prone), attrs.
- **Decision:** **Pydantic v2** everywhere contracts cross a boundary.

### 2.3 PydanticAI — **Adopt behind an adapter, with caution**

- **Why suitable (if it fits):** PydanticAI is a Pydantic-team agent framework
  offering typed tools, structured output, dependency injection and
  provider-agnostic model access — a reasonable foundation for *individual
  agent reasoning steps*.
- **Why cautious:** It is relatively young; its API surface has already had a
  breaking major release. We must not couple orchestration to it.
- **Verified evidence (checked 2026):** PydanticAI reached **v1.0 in September
  2025** with a stability commitment, then shipped **v2.0 in June 2026** with a
  breaking API overhaul (`result_type` → `output_type`, `system_prompt` →
  `instructions`). It is **MIT-licensed**, **provider-agnostic** (OpenAI,
  Anthropic, Gemini, DeepSeek, Ollama, 15+ providers), and its core value is
  **typed structured output** (`output_type=BaseModel`) with self-repair
  (`output_validator`/`ModelRetry`). It is a **library, not a hosted platform** —
  durability/orchestration is explicitly left to an engine *we* choose and
  operate. That is exactly the imove split (imove owns orchestration; PydanticAI
  executes a step). It has built-in human-in-the-loop tool approval and
  OpenTelemetry observability (via the paid Logfire product, which we will not
  use).
- **Consequence of evidence:** pin the exact minor version; the v2 API must be
  the target of any adapter, and the adapter must be the *only* place PydanticAI
  types appear.
- **Alternatives:** Raw provider SDKs (OpenAI/Anthropic) with hand-rolled tool
  loops; LangChain (overweight, leaks abstractions); a custom thin tool-loop.
- **Trade-offs:** Using a framework speeds tool/structured-output handling but
  adds a dependency whose behaviour we must pin with tests.
- **Integration risk:** **Medium-high** (API churn, provider coverage). Mitigate
  by isolating it behind `AgentRuntimeAdapter`.
- **First release:** Yes, but only as **one** runtime adapter; the system must
  run with a trivial deterministic adapter for tests.
- **Decision:** **PydanticAI as the primary LLM agent adapter**, wrapped so it is
  replaceable. Verify its exact current capabilities (tool schema, streaming,
  structured output, retries) at implementation time. Document uncertainty
  (A4 in document 01).

### 2.4 Agent runtime adapters — **Adopt the adapter pattern**

- **Why suitable:** imove owns orchestration; execution backends must be
  swappable (product decision). A narrow `AgentRuntimeAdapter` interface
  (`run_step`, `supports(capability)`, streaming hooks) makes this possible.
- **Alternatives:** Hard-coupling to one framework (rejected — violates a
  product decision and review question R9).
- **Decision:** Adapter interface with three implementations:
  1. `DeterministicAdapter` (for tests and CI).
  2. `PydanticAIAgentAdapter` (primary LLM).
  3. `OpenCodeACPAdapter` (candidate; see 2.5).

### 2.5 OpenCode ACP — **Candidate integration, not an assumed dependency**

- **Why considered:** OpenCode's Agent Client Protocol (`opencode acp`) could let
  imove delegate *coding/terminal* steps to a running OpenCode instance.
- **Verified evidence (checked 2026):** ACP is real and documented. It is
  **JSON-RPC over stdio** (newline-delimited messages on stdin/stdout), **ACP
  protocol version 1**, using the `@agentclientprotocol/sdk`. `opencode acp`
  starts a **private OpenCode server**, opens **no network port**, serves many
  sessions in one process, and exits when the client closes stdin. Documented
  methods include `initialize`, `session/new`, `session/prompt`, with
  notifications `session/update`, `tool_call`, and `permission.asked`. This means
  a viable adapter is a **child process** we spawn and speak JSON-RPC to — not a
  network service we assume is running.
- **Current status:** The protocol is documented, but we have not yet verified
  the exact method surface, streaming payload shape, or permission semantics we
  need against a live install. We must consult the ACP docs and a running
  `opencode acp` before committing to it.
- **Alternatives:** A plain HTTP/process tool executor; PydanticAI with
  shell/file tools.
- **Trade-offs:** If ACP is stable, it gives imove strong "do real work in a
  repo" capability cheaply; if not, it is a maintenance liability.
- **Integration risk:** **High until verified.**
- **First release:** **No.** Keep the adapter placeholder and evaluate ACP
  during the hackathon phase against real docs and a live process.
- **Decision:** **OpenCode ACP is a candidate adapter.** Do not build first-release
  features that depend on it.

---

## 3. Workflow execution

### 3.1 Temporal — **Defer; do not adopt in first release**

- **Why considered:** Temporal provides durable, long-running workflows, retries,
  timers and history — exactly the durable-execution semantics we need.
- **Why not now:** It requires a Temporal server cluster (or `temporalite`), a
  gRPC boundary, worker registration, and a distinct programming model. That is
  significant operational and cognitive cost for a modular monolith whose
  durability can be met by an event-sourced state machine in Postgres.
- **Verified evidence (checked 2026):** A production self-hosted Temporal
  service is **not** a single process — it runs **frontend, history, matching and
  worker** services over PostgreSQL (or Cassandra) plus optional Elasticsearch
  for visibility, with a minimum on the order of **~2 GB RAM across multiple
  containers**. The bundled **dev server (`temporal server start-dev`) is
  explicitly laptop-only and loses workflow state on restart**; `temporalite`
  is a Go binary on SQLite intended **only for development**. Temporal's own
  guidance is to use Temporal Cloud or a self-hosted multi-service deployment
  for anything real. This is disproportionate infrastructure for a first-release
  modular monolith.
- **Alternatives:** imove-owned orchestration engine (adopted), Celery (job
  queue, weaker durable state), Dramatiq, Prefect (data-orchestration tilt).
- **Trade-offs:** Our engine reimplements retries/leases/timers that Temporal
  provides; we accept that cost now to avoid premature infrastructure.
- **Integration risk (if adopted later):** High — requires re-mapping the
  orchestration module. The adapter/port design keeps this tractable.
- **Decision:** **Imove-owned orchestration engine** (document 08). Re-evaluate
  Temporal when (a) workflows routinely span days, (b) we need cross-service
  durable sagas, or (c) a team member owns Temporal operations. Recorded as
  ADR-004.

### 3.2 Imove-owned orchestration engine — **Adopt**

- **Why suitable:** A durable state machine persisted in Postgres with
  lease-based workers gives: resume-after-crash, retries with backoff, timeouts,
  idempotency, and full auditability — without new infrastructure.
- **Decision:** Adopt. Detailed in document 08.

---

## 4. Data

### 4.1 PostgreSQL — **Adopt (primary database + event store + outbox)**

- **Why suitable:** One durable store for relational state, the append-only
  event log, and the transactional outbox. `LISTEN/NOTIFY` (or the outbox
  poller) removes the need for a broker. JSONB handles flexible event payloads.
- **Alternatives:** SQLite (insufficient for concurrent event writes and
  multi-process workers), MySQL (fine but weaker JSONB/`LISTEN` story), CockroachDB
  (premature).
- **Trade-offs:** Postgres is a single point of failure; mitigated by standard
  backups and replicas (deferred).
- **First release:** Yes.
- **Decision:** **PostgreSQL 16+.**

### 4.2 Durable event history — **Adopt (Postgres append-only `events` table)**

- **Why suitable:** A dedicated event store gives replay, audit, and rebuild
  capability. Implemented in Postgres rather than a specialist store to keep the
  stack small.
- **Alternatives:** EventStoreDB, Kafka/Kafka Streams, AWS DynamoDB streams —
  all premature for a modular monolith.
- **Decision:** Append-only `events` table with sequence numbers and
  per-aggregate versioning (document 05).

### 4.3 Object storage — **Adopt (S3-compatible)**

- **Why suitable:** Generated documents, research evidence and artifacts are
  large, immutable binaries that do not belong in Postgres.
- **Alternatives:** Store files on a shared volume (fine for dev, weak for
  backup/scaling), store blobs in Postgres (bloats DB, hurts performance).
- **Trade-offs:** Adds a second store; abstracted behind `ObjectStore` so dev
  uses MinIO and prod uses any S3-compatible provider.
- **First release:** Yes (artifacts are core to evidence/verification).
- **Decision:** **S3-compatible object storage; MinIO in dev.**

### 4.4 Redis — **Defer**

- **Why considered:** Caching and pub/sub.
- **Why not now:** No first-release requirement needs Redis. Caching is served by
  TanStack Query + Postgres reads; pub/sub by the outbox + SSE. Adding Redis now
  is infrastructure without a justifying requirement.
- **Decision:** **Not in the first release.** Adopt when a measured requirement
  (e.g. hot read cache under load, cross-replica pub/sub) appears. Recorded as
  ADR-005.

---

## 5. Communication

### 5.1 HTTP (REST) for commands/queries — **Adopt**

- **Why suitable:** Simple, cacheable, tool-friendly, well-understood. Commands
  and queries are naturally resource-shaped (missions, approvals, executions).
- **Alternatives:** GraphQL (flexibility we do not need), gRPC (unnecessary
  between a browser and backend).
- **Decision:** **REST** with an OpenAPI spec (document 06).

### 5.2 Server-Sent Events (SSE) for live updates — **Adopt**

- **Why suitable:** Unidirectional server→client live updates over HTTP; natively
  supported by browsers and FastAPI (`StreamingResponse`); simpler and more
  proxy-friendly than WebSockets.
- **Alternatives:** Polling (wasteful, feels laggy), WebSockets (see below).
- **Trade-offs:** SSE is one-way; client-initiated actions use normal POSTs,
  which is exactly our interaction model.
- **Decision:** **SSE** for event streams, with reconnection + `Last-Event-ID`
  replay (document 05).

### 5.3 WebSockets — **Defer**

- **Why considered:** Bidirectional realtime.
- **Why not now:** Every first-release interaction is "client issues a command,
  server streams state"; there is no server-push *input* channel that cannot be
  a POST. SSE is sufficient.
- **Decision:** **Defer.** Adopt WebSockets only if a genuine bidirectional
  requirement (e.g. interactive agent console with server-initiated prompts)
  emerges.

---

## 6. Infrastructure

### 6.1 Docker-based development and deployment — **Adopt**

- **Why suitable:** Reproducible dev (Compose: postgres + minio + backend + web)
  and a deployment artefact that runs anywhere; avoids "works on my machine".
- **Alternatives:** Bare-metal setup (fragile), full PaaS (paid).
- **Decision:** **Docker + Docker Compose** for dev; container image + Compose
  (or a single-host orchestrator) for prod. No Kubernetes in the first release.

### 6.2 Cost policy

- **Principle:** avoid paid infrastructure unless necessary. Dev is free
  (local Postgres + MinIO). Production uses the cheapest viable Postgres +
  S3-compatible host; agent LLM costs are a deployment decision with a
  **cost-aware execution budget** (per-mission spend cap — see document 08).
- **Decision:** Document a concrete cost envelope in document 11.

---

## 7. Summary of final decisions

| Area | Decision | First release? |
|---|---|---|
| Web app | React + TS + Vite + TanStack Router/Query + Tailwind + shadcn/ui | Yes |
| Graph UI | React Flow (@xyflow/react) | Yes, gated |
| Backend | Python + FastAPI + Pydantic v2 | Yes |
| Agent reasoning | PydanticAI behind `AgentRuntimeAdapter` | Yes (swappable) |
| Coding execution | OpenCode ACP | **No** (candidate) |
| Workflows | imove-owned orchestration engine | Yes |
| Workflows (Temporal) | Deferred | No |
| Database | PostgreSQL (state + events + outbox) | Yes |
| Object storage | S3-compatible (MinIO in dev) | Yes |
| Redis | Deferred | No |
| Realtime | SSE | Yes |
| WebSockets | Deferred | No |
| Infra | Docker Compose | Yes |
