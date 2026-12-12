# Deploy imove on Oracle Cloud "Always Free"

Oracle's **Always Free** tier gives a genuinely free, **always-on** VM — no sleep,
no expiry. One VM runs the entire imove stack (nginx + FastAPI + worker +
PostgreSQL + MinIO) via `docker compose`, so the app is self-contained at
`http://<VM-public-ip>/`.

> Note: Oracle requires a credit card at **signup for identity verification only**
> — the Always Free resources are not charged.

---

## 1. Create the account and VM (one-time)

1. Sign up at https://www.oracle.com/cloud/free/ (card required for verification).
2. In the console: **Compute → Instances → Create instance**.
3. **Image:** Ubuntu 22.04 (or 24.04).
4. **Shape:** choose an **Always Free-eligible** shape:
   - **VM.Standard.A1.Flex** (ARM Ampere) — set **4 OCPU / 24 GB RAM** (max free),
     *or*
   - **VM.Standard.E2.1.Micro** (AMD) — 1 GB RAM (works, but tighter for Postgres+worker).
   - Recommended: **Ampere A1, 4 OCPU / 24 GB**.
5. **Boot volume:** leave default (the free boot volume is up to 200 GB total).
6. **SSH keys:** download the **private key** and keep it — this is how we connect.
7. Click **Create**, then note the **Public IP** from the instance details.

## 2. Open ports (default VCN security list)

By default the VCN's security list blocks everything. In the instance's VCN,
add an **Ingress rule** to allow:

| Source | Protocol | Port |
|---|---|---|
| `0.0.0.0/0` | TCP | `80` |

(Optionally also `443` for TLS later, and `22` is usually already open for SSH.)

## 3. Deploy

From your **local machine**, SSH in and run the setup script (it installs Docker,
clones the repo, and starts the stack):

```powershell
ssh -i <path-to-private-key> ubuntu@<VM-public-ip>
```

Then on the VM:

```bash
# If the repo is public:
git clone https://github.com/amigroup-zw/imove-.git
cd imove-
bash deploy/oracle/setup.sh
```

The setup script:
1. Installs Docker + the Compose plugin.
2. Clones the repo (skips if already present).
3. Generates `.env` with random Postgres/MinIO passwords.
4. Runs `docker compose -f docker-compose.prod.yml up -d --build`.

## 4. Verify

```
http://<VM-public-ip>/               → login screen (demo@imove.local / imove-demo)
http://<VM-public-ip>/healthz        → {"status":"ok"}   (via nginx → backend)
http://<VM-public-ip>/readyz         → {"status":"ok"}
```

Then: create a mission → **Plan** → **Start** → watch the worker drive it to
`COMPLETED` in the Agent Theatre.

## 5. Operations

```bash
cd imove-
docker compose -f docker-compose.prod.yml logs -f backend   # follow backend logs
docker compose -f docker-compose.prod.yml logs -f worker    # follow worker logs
docker compose -f docker-compose.prod.yml restart backend   # restart
```

## 6. (Optional) TLS with a domain

Point an A record at the VM's public IP and use `certbot` + the `web` nginx
container, or put Cloudflare in front (proxied DNS → free HTTPS).

---

## Private repository note

If `amigroup-zw/imove-` is **private**, `git clone` will prompt for credentials.
Either:
- Use a GitHub **personal access token**: `git clone https://<token>@github.com/amigroup-zw/imove-.git`, or
- Copy the code up with `scp -r` from your local machine, or
- Use `gh auth login` on the VM.
