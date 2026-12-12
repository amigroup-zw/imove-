# 13 — Architecture Decision Records

> Status: Architecture specification (v1.0)

Important decisions and why alternatives were rejected. Each ADR is immutable;
amendments are new ADRs, not edits.

---

## ADR-001 — Web-first platform

- **Decision:** imove is a web-first product (not a native/mobile-first app).
- **Context:** the previous imove was a mobile/Expo app. The new scope (hybrid
  operational overview + immersive Agent Theatre + dense mission workspaces)
  favours a large-screen, information-dense web interface.
- **Alternatives rejected:** native mobile (poor fit for an engineering
  workstation with graphs and dense tables); desktop Electron/Tauri (adds
  distribution cost without web reach).
- **Consequence:** React web app; mobile is a future surface, not v1.

---

## ADR-002 — Modular monolith over microservices

- **Decision:** single deployable backend with strictly bounded modules.
- **Context:** the first release must be maintainable, testable and cheap to run.
  Microservices introduce network partitioning, distributed transactions and
  duplicated infrastructure with no first-release benefit.
- **Alternatives rejected:** microservices (premature); a single unlayered
  "god module" (unmaintainable).
- **Consequence:** modules communicate in-process + via the event log; they can
  be extracted later if scale demands (boundaries already exist).

---

## ADR-003 — Imove-owned orchestration engine over Temporal (for v1)

- **Decision:** a durable, lease-based state machine persisted in PostgreSQL,
  owned by imove, for v1. Temporal is deferred.
- **Evidence (2026):** a production self-hosted Temporal service is multi-process
  (frontend/history/matching/worker) over Postgres/Cassandra + optional
  Elasticsearch, ~2 GB RAM minimum across containers; the bundled dev server
  loses state on restart. That is disproportionate for a v1 modular monolith.
  PydanticAI itself documents durable execution as "an engine you choose and
  operate" — it is orthogonal to our engine.
- **Alternatives rejected (for v1):** Temporal (cost), Celery/Dramatiq (job
  queue, weak durable state model), Prefect (data-orchestration tilt).
- **Consequence:** we reimplement retries/leases/timers; revisit Temporal when
  workflows span days, cross-service sagas appear, or someone owns its ops.

---

## ADR-004 — PydanticAI as one replaceable adapter, not the orchestration

- **Decision:** use PydanticAI (pinned) **only** as an `AgentRuntimeAdapter` for
  individual reasoning steps; imove owns all orchestration.
- **Evidence (2026):** PydanticAI v1.0 shipped Sept 2025; v2.0 shipped June 2026
  with a **breaking** API overhaul. It is MIT, provider-agnostic, and strong on
  typed structured output. It is a library, not a runtime — durability is our
  responsibility. The v2 breaking change confirms the need to isolate it.
- **Alternatives rejected:** coupling orchestration to PydanticAI (locked to a
  young framework); LangChain (overweight, leaky abstractions); raw provider
  SDKs (more boilerplate, less structured-output safety).
- **Consequence:** adapters are swappable; the rest of the system never imports
  PydanticAI types.

---

## ADR-005 — PostgreSQL as the single primary store (state + events + outbox)

- **Decision:** one Postgres instance holds relational state, the append-only
  event log, and the transactional outbox.
- **Alternatives rejected:** separate event store (EventStoreDB/Kafka) —
  premature; SQLite — insufficient for multi-process workers; blobs in Postgres —
  object storage is used instead.
- **Consequence:** single operational dependency; `LISTEN/NOTIFY`/outbox removes
  the need for a broker.

---

## ADR-006 — No Redis, no broker, no WebSockets in v1

- **Decision:** defer Redis, message brokers, and WebSockets.
- **Evidence/rationale:** no v1 requirement needs them. Live updates are
  unidirectional (SSE over HTTP); caching is covered by TanStack Query +
  Postgres; pub/sub by the outbox.
- **Consequence:** fewer moving parts; each is adoptable later behind the same
  interfaces when a measured requirement appears.

---

## ADR-007 — SSE over WebSockets for live updates

- **Decision:** Server-Sent Events for the live event stream.
- **Alternatives rejected:** WebSockets (bidirectional capability we do not
  need), polling (wasteful, laggy).
- **Consequence:** one-way server→client updates with `Last-Event-ID` replay;
  client mutations use normal POSTs.

---

## ADR-008 — OpenCode ACP is a candidate adapter, not a dependency

- **Decision:** treat `opencode acp` as an unverified candidate for
  coding/terminal steps; do not build v1 features on it.
- **Evidence (2026):** ACP is documented as JSON-RPC over stdio (ACP v1),
  `initialize`/`session/new`/`session/prompt` methods, `session/update`/
  `tool_call`/`permission.asked` notifications; `opencode acp` spawns a private
  server with no network port. Feasible as a child-process adapter, but the
  exact surface needs verification against a live install.
- **Alternatives rejected:** assuming ACP is available (fragile).
- **Consequence:** an adapter placeholder; verification during the hackathon phase.

---

## ADR-009 — Independent verification is mandatory; no self-verification

- **Decision:** an agent can never mark its own work verified; verification uses
  a distinct verifier (agent or deterministic checks) and evidence.
- **Context:** the product's core trust proposition ("never represent an action
  as completed without evidence").
- **Consequence:** `verification.passed` requires an independent verifier;
  verifier ≠ executor is enforced and tested.

---

## ADR-010 — Approval authority is server-side only

- **Decision:** approvals are rows created by the backend and decided by an
  authenticated human; client/agent `approved`/`authorized`/`verified` flags are
  rejected.
- **Consequence:** no trust in client or agent authority claims; the security
  checklist (document 09 §12) is the enforcement contract.

---

## ADR-011 — Action classification as the authority model

- **Decision:** every execution carries a backend-assigned `action_class`
  (`read_only`, `reversible`, `external_communication`, `irreversible`,
  `financial`) that drives approval requirements.
- **Alternatives rejected:** a coarse "allow/deny" toggle (too blunt); trusting
  agents to self-classify (unsafe).
- **Consequence:** a single, testable classification function governs authority.

---

## ADR-012 — Defer Dossier and BAND integration

- **Decision:** Dossier is a separate hackathon product; BAND Desktop has no
  assumed integration API.
- **Consequence:** imove is built standalone; Dossier may reuse imove modules as
  a library but remains separately scoped.

---

## ADR-013 — WebSockets adopted for desktop control (reverses ADR-007 deferral)

- **Decision:** WebSockets are now adopted for **remote desktop control of BAND
  Desktop**. A local bridge agent captures the BAND window and injects input;
  the backend relays frames and input between the bridge and a browser viewer.
- **Why now (evidence):** unlike the SSE-based agent event stream (which stays
  unidirectional), desktop control is genuinely **bidirectional and
  low-latency**: video-like frames flow bridge → viewer while pointer/keyboard
  events flow viewer → bridge. Polling or SSE cannot serve the input direction.
  This is the "genuinely necessary" condition ADR-007 left open.
- **Alternatives rejected:**
  - Assuming a BAND Desktop integration API (explicitly unverified — ADR-012).
  - A third-party remote-desktop service (paid, and leaks control to a vendor).
  - Screen sharing without input (does not satisfy "control").
- **Security constraints:** bridge uses a shared secret (`DESKTOP_BRIDGE_TOKEN`,
  fail-closed when unset); viewers use their authenticated session; input is
  scoped to the matched process window; queues are bounded; token travels in the
  WS query string (TLS required in production).
- **Consequence:** ADR-007's "defer WebSockets" remains correct for agent events;
  this ADR adds WebSockets only for desktop control.

---

## Open (unresolved) decisions

| # | Question | When to decide |
|---|---|---|
| U1 | Which LLM provider/model(s) for agents | Deployment time (not architecture) |
| U2 | Whether OpenCode ACP is viable for coding steps | Hackathon phase, against live docs |
| U3 | Managed vs self-hosted Postgres in prod | Deployment time (cost/convenience) |
| U4 | Whether to add a search index (pgvector/tsvector) for memory retrieval | Phase 5, based on memory retrieval needs |
