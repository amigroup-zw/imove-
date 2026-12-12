# Deploying imove backend on Google Cloud Platform

The imove backend is a **modular monolith**: the FastAPI API and the durable
orchestration worker run together in one container (`apps/backend/start.sh`).

Recommended GCP topology:

```
Cloud Run (1 service)  →  runs API + worker (min 1 instance, CPU always allocated)
        │
        ├── Cloud SQL for PostgreSQL (imove-db)
        └── Cloud Storage (optional; artifacts fall back to inline storage)
```

---

## 1. Prerequisites

- A GCP project (here: `imove-517513`).
- The deploying account must have access (see "Access" below).
- Enable APIs:

```bash
gcloud config set project imove-517513

gcloud services enable \
  run.googleapis.com \
  sqladmin.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  compute.googleapis.com \
  serviceusage.googleapis.com
```

---

## 2. Create the PostgreSQL database (Cloud SQL)

```bash
# Cheapest tier to start; ~$8/mo. Provisioning takes ~5–10 minutes.
gcloud sql instances create imove-db \
  --database-version=POSTGRES_15 \
  --tier=db-f1-micro \
  --region=us-central1 \
  --root-password="<strong-root-password>"

gcloud sql databases create imove --instance=imove-db

gcloud sql users create imove \
  --instance=imove-db \
  --password="<strong-app-password>"
```

> Note the **instance connection name**: `imove-517513:us-central1:imove-db`.
> Cloud Run reaches it via a Unix socket (no public IP, no VPC connector needed).

---

## 3. Deploy the backend to Cloud Run

Build and deploy from source (Cloud Build builds the Dockerfile — no local
Docker required):

```bash
gcloud run deploy imove \
  --source ./apps/backend \
  --region us-central1 \
  --platform managed \
  --port 8000 \
  --allow-unauthenticated \
  --min-instances=1 \
  --no-cpu-throttling \
  --timeout=3600 \
  --add-cloudsql-instances=imove-517513:us-central1:imove-db \
  --set-env-vars "DATABASE_URL=postgresql+asyncpg://imove:<app-password>@/imove" \
  --set-env-vars "DB_HOST=/cloudsql/imove-517513:us-central1:imove-db" \
  --set-env-vars "CORS_ORIGINS=https://<your-vercel-domain>" \
  --set-env-vars "DEFAULT_MISSION_BUDGET_MINOR=500" \
  --set-env-vars "WORKER_LEASE_SECONDS=60"
```

Notes:
- `--min-instances=1` + `--no-cpu-throttling` keep the **worker** running even
  with no traffic. Cloud Run may restart an instance (deploys, crashes); the
  durable engine resumes safely via its lease model.
- `--timeout=3600` maximizes the SSE stream lifetime; clients reconnect with
  `Last-Event-ID`.

### (Optional) Object storage — Cloud Storage with S3 interop

The writer already falls back to inline storage without this. To enable real
artifact storage:

1. Create a bucket: `gcloud storage buckets create gs://imove-artifacts --location=us-central1`
2. In GCS **Settings → Interoperability**, create an **HMAC key** for a service account.
3. Add to the Cloud Run env vars:
   ```
   OBJECT_STORE_ENDPOINT=https://storage.googleapis.com
   OBJECT_STORE_ACCESS_KEY=<HMAC access key id>
   OBJECT_STORE_SECRET_KEY=<HMAC secret>
   OBJECT_STORE_BUCKET=imove-artifacts
   OBJECT_STORE_REGION=us-central1
   ```

---

## 4. Point the frontend at the backend

The Cloud Run service URL looks like `https://imove-<hash>-uc.a.run.app`.
Set it on Vercel and redeploy the frontend:

```bash
cd apps/web
vercel env add VITE_API_BASE production   # = https://imove-<hash>-uc.a.run.app
vercel deploy --prod
```

---

## 5. Verification

```bash
gcloud run services describe imove --region us-central1
curl https://imove-<hash>-uc.a.run.app/healthz    # → {"status":"ok"}
curl https://imove-<hash>-uc.a.run.app/readyz     # → {"status":"ok"} once DB is reachable
```

Then log in at the Vercel URL (`demo@imove.local` / `imove-demo`), create a
mission, **Plan**, **Start**, and watch the worker drive it to `COMPLETED`.

---

## Access (required before deploying)

The backend must be deployed by an account with access to `imove-517513`.
Grant one of these to the deploying account (`eng.mutare@gmail.com`):

- **Least privilege:** `roles/run.admin`, `roles/cloudsql.admin`,
  `roles/cloudbuild.builds.editor`, `roles/artifactregistry.admin`,
  `roles/iam.serviceAccountUser`, `roles/serviceusage.serviceUsageAdmin`
  (plus `roles/storage.admin` if using GCS).
- **Simplest for a single-developer project:** `roles/editor` or `roles/owner`.

```bash
gcloud projects add-iam-policy-binding imove-517513 \
  --member="user:eng.mutare@gmail.com" \
  --role="roles/editor"
```
