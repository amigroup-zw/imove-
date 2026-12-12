# 11 — Deployment Architecture

> Status: Architecture specification (v1.0)

Local development, containers, production deployment, environment configuration
and infrastructure costs. Principle: **affordable, reproducible, no unnecessary
paid services.**

---

## 1. Local development

**Prerequisites:** Docker (with Compose), Node 20+, Python 3.11+ (for backend
tooling outside the container if desired).

**`docker-compose.yml`** (dev):

| Service | Image / role | Notes |
|---|---|---|
| `postgres` | `postgres:16` | state + events + outbox; named volume |
| `minio` | `minio/minio` | S3-compatible object storage; named volume |
| `backend` | imove backend image (uvicorn) | hot-reload via volume mount |
| `worker` | same backend image, `--worker` | runs orchestration/verification loops |
| `web` | Vite dev server (or static build) | HMR in dev |

- One command boots everything: `docker compose up`.
- Migrations run automatically at backend start (Alembic) in dev, or via an
  explicit `docker compose run backend alembic upgrade head`.
- Seeds: a demo user + deterministic agents for tests/demos.

---

## 2. Environment configuration

Configuration is **environment-driven** (12-factor), assembled in one
`config.py`; no committed secrets.

| Variable | Purpose | Example (dev) |
|---|---|---|
| `DATABASE_URL` | Postgres DSN | `postgresql://imove:…@postgres:5432/imove` |
| `OBJECT_STORE_ENDPOINT` / `_KEY` / `_SECRET` / `_BUCKET` | S3-compatible store | `http://minio:9000` |
| `SESSION_TTL` | session lifetime | `86400` |
| `LLM_PROVIDER` / `LLM_MODEL` / `LLM_API_KEY` | agent runtime | deployment-time |
| `DEFAULT_MISSION_BUDGET_MINOR` | spend cap default | `500` |
| `WORKER_LEASE_SECONDS` | lease duration | `60` |
| `CORS_ORIGINS` | allowed web origins | `http://localhost:5173` |

Profiles: `.env.dev`, `.env.prod` (never committed; `.env.example` committed).

---

## 3. Production deployment (first release)

**Topology (single host or small VPS):**

```
 ┌─────────────────────────────────────────────┐
 │  nginx (TLS termination, static web build)  │
 │   ├── /            → web static files        │
 │   ├── /api/*       → backend (uvicorn)       │
 │   └── /api/*/stream→ backend (SSE passthrough)│
 └──────────────┬──────────────────────────────┘
                │
   ┌────────────┴─────────────┐
   │ backend (uvicorn)        │  worker (same image)
   │  · FastAPI API           │  · orchestration loops
   └────────────┬─────────────┘  · verification loops
                │
   ┌────────────▼─────────────┐
   │ PostgreSQL (managed or    │
   │  self-hosted with backup) │
   └────────────┬─────────────┘
                │
   ┌────────────▼─────────────┐
   │ Object storage (S3-compat │
   │  e.g. R2 / MinIO / S3)    │
   └──────────────────────────┘
```

- **SSE passthrough:** nginx must disable buffering for `/stream` routes
  (`proxy_buffering off`, long `proxy_read_timeout`).
- **Scaling (later):** the API can run multiple replicas; the worker scales
  horizontally because lease-based concurrency is safe across processes (Postgres
  `FOR UPDATE SKIP LOCKED`). No new infrastructure is required for that step.

---

## 4. CI/CD

- **CI:** lint + typecheck (frontend) + `pytest` (backend) + Alembic migration
  check + OpenAPI drift check + event-schema validation. Runs on every PR.
- **Artifacts:** build a backend image and the web static bundle.
- **CD (first release):** a single deploy job that runs migrations then restarts
  the containers (`docker compose pull && up -d`). No Kubernetes.

---

## 5. Observability and operations

- JSON logs with `correlation_id`; ship to stdout, collect via `docker logs` or
  a simple log aggregator (deferred).
- Metrics endpoint (`/metrics`, Prometheus format) exported by the backend;
  a lightweight Prometheus + Grafana pair is **optional** in prod (deferred).
- Health endpoints: `/healthz` (liveness), `/readyz` (DB + object store reachable).

---

## 6. Infrastructure costs (envelope)

| Resource | Dev | Production (est. first release) |
|---|---|---|
| Postgres | $0 (local) | ~$15–30/mo (managed small) or $0 self-hosted |
| Object storage | $0 (MinIO) | ~$5/mo (R2/S3, low volume) |
| Compute (API+worker) | $0 | ~$10–20/mo (small VPS) |
| LLM provider | $0 (free/local models for dev) | variable; capped per mission by budget |
| **Total (non-LLM)** | **$0** | **~$30–55/mo** |

- **No Redis, no Temporal, no message broker, no Kubernetes, no paid
  observability, no paid agent platform** in the first release — these are the
  costs this architecture deliberately avoids (document 03).
- Agent LLM cost is the only variable cost and is governed by the per-mission
  budget cap (document 08 §7), not unbounded.

---

## 7. Backup and recovery

- **Postgres:** nightly `pg_dump` + WAL archival for PITR; tested restore.
- **Object storage:** versioning enabled; artifacts are immutable (`sha256`).
- **Recovery objective:** restore state + events from Postgres; artifacts from
  object storage; no data should exist only in a process.
- A documented, rehearsed restore runbook is a milestone deliverable.
