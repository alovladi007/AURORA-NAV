# Deploying AURORA-NAV to Google Cloud Run

One command deploys the whole stack into your current gcloud project:

```bash
gcloud auth login                      # if not already authenticated
gcloud config set project YOUR_PROJECT # project must have billing enabled

export REDIS_URL='rediss://default:<password>@<host>.upstash.io:6379'
./deploy/gcp/deploy.sh
```

If `REDIS_URL` is unset, the script prompts for it. The script is
idempotent — re-run it after any failure and it picks up where it left
off (existing resources are reused, secrets keep their values).

## What it creates (region `us-central1` by default)

| Resource | Details |
|---|---|
| Artifact Registry `aurora-nav` | `backend:latest`, `frontend:latest` images built by Cloud Build |
| Cloud SQL `aurora-nav-pg` | PostgreSQL 15, `db-f1-micro`, 10GB HDD; database `aurora`, user `aurora`, PostGIS enabled |
| Secret Manager | `aurora-secret-key`, `aurora-db-password`, `aurora-database-url`, `aurora-redis-url` |
| Cloud Run `aurora-backend` | public; runs migrations + seeder on boot, then uvicorn |
| Cloud Run `aurora-frontend` | public; `NEXT_PUBLIC_API_URL` baked in at build time |
| Cloud Run `aurora-worker` | internal, always-on (`--min-instances 1 --no-cpu-throttling`), Celery worker |
| Cloud Run `aurora-beat` | internal, always-on, single instance, Celery beat |

Order matters and the script handles it: the backend service is deployed
first so its public URL can be passed as the `NEXT_PUBLIC_API_URL` build
arg to the frontend image (Next.js bakes `NEXT_PUBLIC_*` into the client
bundle at build time), and the backend's `CORS_ORIGINS` is pinned to the
frontend URL once that exists.

## Notable mechanics

- **Cloud SQL from Cloud Run** uses the connector
  (`--add-cloudsql-instances`) plus a unix-socket DSN:
  `postgresql://aurora:...@localhost/aurora?host=/cloudsql/<connection-name>`.
  The `localhost` only satisfies URL validation; libpq routes to the
  socket in `?host=`.
- **PostGIS** is enabled by a one-off Cloud Run *job* (`aurora-db-init`)
  that runs `psql -c 'CREATE EXTENSION IF NOT EXISTS postgis'` through
  the connector using the backend image (which ships `psql`) — no public
  IP or local psql needed.
- **Upstash over TLS**: Celery/kombu refuses a `rediss://` broker URL
  without `ssl_cert_reqs`; the script appends `?ssl_cert_reqs=required`
  automatically (redis-py accepts the same parameter).
- **Celery on Cloud Run**: services must listen on `$PORT`, so worker
  and beat run a stdlib `http.server` alongside Celery to satisfy the
  TCP health probe.

## Verification

The script ends with smoke tests: backend `/health`, demo Admin login
(`admin@aurora-nav.example.com` / `admin123`), a real INS-drift
simulation call, a frontend HTTP 200, and a grep for the seeder's log
line.

## Cost at idle (approximate, list prices)

| Item | $/month |
|---|---|
| `aurora-worker` (1 vCPU always-on) | ~50 |
| `aurora-beat` (1 vCPU always-on) | ~49 |
| Cloud SQL db-f1-micro + 10GB HDD | ~10 |
| `aurora-backend` / `aurora-frontend` (scale to zero) | ~0 |
| **Total** | **~110** |

The always-on Celery pair dominates. If that's too much for a demo, the
cheap variant is running the worker with `--min-instances 0` accepting
that queued mission runs only execute while an instance is up, or
folding beat into the worker (`celery worker -B`) to save ~$49. The
interactive demo simulations run synchronously in the backend and don't
need the worker at all.

## Teardown

Everything lives in one project:

```bash
gcloud projects delete YOUR_PROJECT
```
