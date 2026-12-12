# 09 — Security and Trust

> Status: Architecture specification (v1.0)

Threat model, permissions, approvals, isolation, provenance and audit
requirements. Establishes what the **backend** enforces versus what is trusted
to agents or the frontend.

---

## 1. Trust boundaries (the core principle)

```
Untrusted: agent LLM output · tool output · client input · agent claims
Trusted:   backend modules · PostgreSQL · object storage (authenticated) ·
           human approval decisions (authenticated server-side)
```

**Nothing from an agent or the frontend is trusted to establish authority,
completion, or verification.** Authority comes from the authenticated user and
the backend's action-classification; completion comes from `execution.completed`;
verification from `verification.passed`.

---

## 2. Threat model

| # | Threat | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| T1 | **Prompt injection** — a document/tool output instructs the agent to do something harmful | High | High | Treat all external content as data; agents act only through the Tool Gateway allow-list; risky actions always require approval; output is never interpreted as instructions by the backend. |
| T2 | Agent self-approves or forges approval | Medium | High | Approvals exist only as server rows; client/agent cannot create a `granted` approval. |
| T3 | Agent fabricates completion/verification | High | High | Verification is independent; no self-certification; results tied to evidence. |
| T4 | Credential/secret exfiltration | Medium | High | Secrets live in env/config only; agents receive no secrets; tool gateway denies secret access. |
| T5 | Tool escapes sandbox (write outside allow-list) | Medium | High | Tool Gateway enforces allow-listed paths/actions; execution in a constrained process/container. |
| T6 | Session hijack / CSRF | Medium | High | Opaque bearer tokens, memory-held (not cookies); SameSite if cookies later; expiry + revocation. |
| T7 | Cross-tenant data access | Low | High | Every query scoped to org; 404 on cross-org; DB-level `org_id` checks. |
| T8 | DoS via runaway agent loops | Medium | Medium | Per-mission concurrency + spend caps + step timeouts + rate limits. |
| T9 | Log/event injection (fake events) | Medium | Medium | Events written only by backend modules through the Event Store, never by clients. |
| T10 | Object-storage data leak | Low | High | Signed, short-lived download URLs; per-org key prefixes; integrity via `sha256`. |

---

## 3. Authentication and session management

- **Login:** email + password (Argon2id hash) in the first release; OIDC/SSO is a
  later option (`users.password_hash` nullable).
- **Session:** opaque 256-bit token, stored hashed (`sessions.token_hash`),
  with `expires_at` and revocation. No JWT for sessions (revocability matters
  more than statelessness here).
- **Rotation:** tokens rotated on privilege change; logout revokes.
- **Rate limiting:** brute-force protection on `/auth/login`.

---

## 4. Role and permission boundaries

| Role | Capability |
|---|---|
| `owner` | Full control: missions, agents, approvals, memory deletion. |
| `approver` | Decide approvals; record decisions. |
| `member` | Create/observe missions; submit messages. |

Enforced **server-side** in the API layer and re-checked in the module
interfaces (defense in depth). The frontend reflects capabilities as UI hints
only — it is not an enforcement point.

---

## 5. Action classification and approval model

| Class | Auto? | Notes |
|---|---|---|
| `read_only` | Yes | Within agent mandate. |
| `reversible` | Yes (mandate) | Recorded and undoable (e.g. draft file). |
| `external_communication` | **No** | Human approval. |
| `irreversible` | **No** | Human approval (delete/overwrite/publish). |
| `financial` | **No** | Human approval, multi-step (confirm + confirm). |

**Enforcement rules:**
1. Every execution carries an `action_class`, assigned by the backend from the
   capability/tool, **never** from the agent.
2. Approvals are rows in the `approvals` table created only by the
   Authorization module.
3. `POST /approvals/{id}/decide` binds the decision to the authenticated user;
   the `decided_by_user_id` is set server-side.
4. Client-submitted `approved`/`authorized`/`verified` flags are ignored and
   rejected. No agent claim of permission is accepted.

---

## 6. Secret management

- Secrets (DB URL, object-store keys, LLM provider keys) are injected via
  environment/config only, never committed, never in event payloads.
- The backend holds secrets in a runtime secret store (env / a single
  `config.py` assembly); agents and adapters receive **only** per-step inputs and
  capability-granted tool access.
- Object-store credentials use scoped keys; artifact downloads use short-lived
  signed URLs.

---

## 7. Tool execution isolation

- **Tool Gateway** is the single choke point for all agent tool calls.
  - **Allow-list** per capability (`web_search`, `read_file`, `write_file`,
    `shell`) with path allow-lists and argument validation.
  - **No network egress by default** except explicitly allowed domains for
    `web_search`.
  - **Resource limits:** per-call timeout, output size caps, file-size caps.
- **Process isolation:** tool calls that execute code run in a constrained
  subprocess (or a container in the worker image) with no access to the
  database, secrets, or the host filesystem outside the mission workspace.
- **Output sanitisation:** tool output is treated as untrusted data; it is
  logged, size-capped, and never executed or trusted as instructions.

---

## 8. Prompt injection protections

- All retrieved documents, web results and tool outputs are treated as **data**,
  not instructions.
- The agent's system prompt is a fixed, server-authored template; retrieved
  content is clearly delimited as untrusted.
- The backend never passes tool/model output into code or SQL unescaped.
- High-risk actions surfaced by injection attempts are caught by the approval
  gate (a compromised instruction still cannot self-authorise a financial action).
- Verification is independent, so an injected instruction cannot "verify" its
  own fabricated result.

---

## 9. Audit trails

- The append-only event log is the audit trail (document 05 §11).
- Immutable to application roles; `occurred_at`, `actor`, `causation_id` give
  who/what/when/why.
- Approvals, decisions, verifications and memory corrections are all events.
- A dedicated audit view (`/missions/{id}/history`) replays the full chain.

---

## 10. Data isolation and privacy

- Multi-tenant isolation by `org_id` at the query layer; cross-org access 404s.
- PII and memory are subject to **right-to-erasure**: `memory.record.deleted`
  marks records deleted and removes them from search; the immutable event log's
  payloads support a documented redaction process for regulatory erasure.
- Original user intention text is immutable (`raw_intention`) and never
  overwritten by derived data.

---

## 11. Backup, recovery and resource limits

- **Backup:** nightly `pg_dump` + WAL-based point-in-time recovery; object
  storage versioned (document 11).
- **Rate limits:** per-user on auth and commands (`429` + `Retry-After`).
- **Resource limits:** per-mission concurrency, spend cap, step timeouts, upload
  size caps, output size caps.

---

## 12. What must be backend-enforced (checklist)

The following are **never** trusted to agents or the frontend:

- [ ] Action classification (`action_class`).
- [ ] Approval decisions and `decided_by_user_id`.
- [ ] Verification verdicts (independent verifier).
- [ ] Mission/agent state transitions.
- [ ] Event authorship (only backend modules append).
- [ ] Role checks and org scoping.
- [ ] Secret access.
- [ ] Budget/spend caps.
- [ ] "Completed" and "verified" truth claims.
