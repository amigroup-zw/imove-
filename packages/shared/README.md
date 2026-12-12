# packages/shared — cross-boundary contracts

This package holds the **machine-readable contracts** shared across the system
boundaries, so that backend and frontend cannot drift silently (Roadmap Phase 0).

- `openapi.json` — the generated OpenAPI 3.1 document for the REST API
  (`/api/v1`), produced from the FastAPI + Pydantic source of truth and committed.
- `schemas/event-envelope.schema.json` — the JSON Schema for the event envelope
  (document 05 §2).

**Governance:**
- The OpenAPI document is generated from code and committed; CI fails on drift.
- Event payload schemas are versioned per event `type`; the envelope schema here
  is the common wrapper every event shares.
- Unknown fields MUST be ignored by consumers (forward compatibility).
