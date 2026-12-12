# 06 — API Specification

> Status: Architecture specification (v1.0)

API boundaries, endpoints, request/response schemas, error handling and
authentication. Base path: `/api/v1`. Format: JSON. Spec source of truth: a
generated OpenAPI document (from FastAPI + Pydantic), checked into the repo.

---

## 1. Authentication and authorization

- **Session auth:** opaque bearer token in `Authorization: Bearer <token>`.
  Issued at login, stored hashed server-side (`sessions.token_hash`).
- **CSRF:** the API is stateless/API-token based; browser clients store the
  token in memory (not cookies), so CSRF surface is avoided. If cookie-based
  sessions are later added, SameSite/CSRF tokens are mandatory.
- **Roles:** `owner`, `approver`, `member` (server-enforced). Only `owner`/
  `approver` may decide approvals. Role checks happen in the backend; the
  frontend only reflects capability hints, never enforces security.
- **Multi-tenancy:** every mission/agent/approval query is scoped to the
  authenticated user's organisation; cross-org access returns 404 (not 403) to
  avoid existence leaks.

---

## 2. Conventions

- **IDs:** UUID strings.
- **Idempotency:** mutating endpoints accept `Idempotency-Key` header; replaying
  a key returns the original response with the same status.
- **Pagination:** `?limit=50&cursor=<opaque>` for list endpoints; responses carry
  `{ items, next_cursor }`.
- **Timestamps:** ISO-8601 UTC.
- **Versioning:** path prefix `/api/v1`.

---

## 3. Error model

All errors use a consistent envelope:

```json
{
  "error": {
    "code": "approval_not_pending",
    "message": "This approval is no longer pending.",
    "details": { "approval_id": "…", "status": "granted" },
    "request_id": "…"
  }
}
```

| HTTP | Meaning | Typical codes |
|---|---|---|
| 400 | Invalid input | `validation_failed` |
| 401 | Unauthenticated | `unauthorized` |
| 403 | Authenticated but not allowed | `forbidden`, `approval_required`, `role_required` |
| 404 | Not found | `not_found` |
| 409 | Conflict / stale version | `stale_version`, `state_conflict`, `duplicate` |
| 422 | Semantic validation | `invalid_state_transition` |
| 429 | Rate limited | `rate_limited` |
| 503 | Dependency unavailable | `dependency_unavailable` |

---

## 4. Endpoints

### 4.1 Auth
| Method | Path | Description |
|---|---|---|
| POST | `/auth/login` | Exchange credentials → `{ token, user }` |
| POST | `/auth/logout` | Revoke session |
| GET | `/auth/me` | Current user + roles |

### 4.2 Missions
| Method | Path | Description |
|---|---|---|
| POST | `/missions` | Create mission (status DRAFT) |
| GET | `/missions` | List missions (filter by status) |
| GET | `/missions/{id}` | Mission detail + task graph summary |
| POST | `/missions/{id}/start` | User approves plan → READY → EXECUTING |
| POST | `/missions/{id}/pause` | Pause mission |
| POST | `/missions/{id}/resume` | Resume mission |
| POST | `/missions/{id}/cancel` | Cancel mission |
| GET | `/missions/{id}/tasks` | Task graph |
| GET | `/missions/{id}/history` | Ordered event replay (audit view) |

### 4.3 Agents
| Method | Path | Description |
|---|---|---|
| GET | `/agents` | Registered agents + capabilities |
| POST | `/agents` | Register an agent definition |
| GET | `/missions/{id}/agents` | Agent assignments on a mission (with state) |

### 4.4 Collaboration
| Method | Path | Description |
|---|---|---|
| GET | `/missions/{id}/proposals` | Proposals |
| GET | `/proposals/{id}` | Proposal detail + objections + evaluations |
| POST | `/missions/{id}/messages` | Send a message (user → agents) |
| GET | `/missions/{id}/messages` | Message history |

### 4.5 Evidence, decisions, artifacts
| Method | Path | Description |
|---|---|---|
| GET | `/missions/{id}/evidence` | Evidence list |
| GET | `/missions/{id}/decisions` | Decisions list |
| POST | `/missions/{id}/decisions` | Record a decision (user intervention) |
| GET | `/missions/{id}/artifacts` | Artifacts |
| GET | `/artifacts/{id}/download` | Signed download URL |

### 4.6 Approvals (human-in-the-loop)
| Method | Path | Description |
|---|---|---|
| GET | `/approvals?status=pending` | Pending approvals (scoped to org) |
| GET | `/approvals/{id}` | Approval detail + context |
| POST | `/approvals/{id}/decide` | `{ "decision": "grant" | "reject", "rationale": "…" }` |

### 4.7 Executions and verifications
| Method | Path | Description |
|---|---|---|
| GET | `/missions/{id}/executions` | Execution history |
| GET | `/executions/{id}` | Execution detail |
| GET | `/missions/{id}/verifications` | Verification results |

### 4.8 Memory
| Method | Path | Description |
|---|---|---|
| GET | `/memory?kind=facts` | Query memory |
| POST | `/memory/{id}/correct` | Submit a correction |
| DELETE | `/memory/{id}` | Mark deleted (right-to-erasure) |

### 4.9 Events (SSE)
| Method | Path | Description |
|---|---|---|
| GET | `/stream` | Global event stream |
| GET | `/missions/{id}/stream` | Per-mission event stream |

---

## 5. Key request/response schemas

### POST /missions
```json
// request
{ "intention": "Research and summarise the current state of…" }

// response 201
{
  "id": "…", "title": "…", "status": "DRAFT",
  "raw_intention": "Research and summarise…",
  "objective": null
}
```

### POST /approvals/{id}/decide
```json
// request — decision is authoritative server-side, tied to the authenticated user
{ "decision": "grant", "rationale": "Approved after reviewing sources." }

// response 200
{ "id": "…", "status": "granted", "decided_by_user_id": "…", "decided_at": "…" }
```

### GET /missions/{id}/history
```json
{
  "items": [
    { "seq": 12, "type": "agent.proposal.submitted", "occurred_at": "…",
      "actor": { "type": "agent", "id": "…" }, "payload": { } }
  ],
  "next_cursor": "…"
}
```

---

## 6. Authorization rules (server-side enforcement)

| Endpoint | Minimum role | Notes |
|---|---|---|
| Create/list missions | `member` | scoped to own org |
| Start/pause/resume/cancel | `owner` | |
| Register agent | `owner` | |
| Decide approval | `owner` or `approver` | decision bound to authenticated user id |
| Record decision | `owner` or `approver` | |
| Memory correct/delete | `owner` | deletion is a right-to-erasure flow |

- **Never** accept `approved`, `authorized`, `verified`, or `decided_by` fields
  from the client. These are always derived server-side from the authenticated
  principal and current state.
- Agent runtimes do **not** call these endpoints with user roles; they act
  through the internal module interfaces, not the public API.

---

## 7. Rate and resource limits

- Per-user rate limits on auth (anti-brute-force) and on command endpoints.
- Per-mission concurrency caps (max parallel agent assignments) enforced by the
  orchestrator.
- Upload size limits on artifact/evidence endpoints.
- Limits are returned via `429` + `Retry-After`.

---

## 8. SSE stream format

```
id: <seq>
event: <event.type>
data: <json envelope>

```
- `id:` carries the event `seq` for `Last-Event-ID` replay.
- `event:` carries the event `type`; the client uses it for type-safe dispatch.
- Heartbeat: a comment line `: keepalive` every 15s.

---

## 9. Contract governance

- The OpenAPI document is generated from code and committed; CI fails if it
  drifts from the committed copy.
- Event payload schemas (document 05) are stored as JSON Schema files alongside
  the OpenAPI spec.
- A breaking API change bumps `/api/v1` → `/api/v2` only after a documented
  deprecation window; the first release stays on v1.
