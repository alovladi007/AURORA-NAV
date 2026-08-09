#!/usr/bin/env bash
#
# AURORA-NAV — one-command deployment to Google Cloud Run.
#
# Creates/updates, all inside the currently configured gcloud project:
#   - Artifact Registry repo "aurora-nav" with backend + frontend images
#   - Cloud SQL PostgreSQL 15 (db-f1-micro) with database "aurora",
#     user "aurora", and the PostGIS extension
#   - Secret Manager secrets: aurora-secret-key, aurora-db-password,
#     aurora-database-url, aurora-redis-url
#   - Cloud Run services: aurora-backend, aurora-frontend (public),
#     aurora-worker, aurora-beat (internal, always-on Celery)
#
# Usage:
#   export REDIS_URL='rediss://default:<password>@<host>.upstash.io:6379'
#   ./deploy/gcp/deploy.sh
#
# (If REDIS_URL is unset the script prompts for it.)
# Optional overrides: PROJECT_ID, REGION (default us-central1).
#
# The script is idempotent — safe to re-run after a failure; existing
# resources are reused and secrets keep their values.
#
# Teardown: everything lives in one project, so delete the project.

set -euo pipefail

# ---------------------------------------------------------------- config
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || true)}"
REGION="${REGION:-us-central1}"
AR_REPO="aurora-nav"
SQL_INSTANCE="aurora-nav-pg"
DB_NAME="aurora"
DB_USER="aurora"
REDIS_URL="${REDIS_URL:-}"

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

command -v gcloud  >/dev/null || die "gcloud not found on PATH"
command -v openssl >/dev/null || die "openssl not found on PATH"
command -v python3 >/dev/null || die "python3 not found on PATH"
[[ -n "$PROJECT_ID" ]] || die "No project set. Run: gcloud config set project <id>  (or export PROJECT_ID)"

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
[[ -f "$REPO_ROOT/backend/pyproject.toml" ]] || die "Cannot locate repo root (expected backend/pyproject.toml)"

if [[ -z "$REDIS_URL" && -t 0 ]]; then
  read -r -p "Paste your Upstash Redis URL (rediss://default:...@...:6379): " REDIS_URL
fi
[[ "$REDIS_URL" == redis://* || "$REDIS_URL" == rediss://* ]] \
  || die "REDIS_URL must start with redis:// or rediss:// (got: '${REDIS_URL:0:12}...')"

# Celery (kombu) refuses a rediss:// broker unless ssl_cert_reqs is in the
# URL; redis-py accepts the same query parameter, so one URL serves both.
if [[ "$REDIS_URL" == rediss://* && "$REDIS_URL" != *ssl_cert_reqs=* ]]; then
  if [[ "$REDIS_URL" == *\?* ]]; then
    REDIS_URL="${REDIS_URL}&ssl_cert_reqs=required"
  else
    REDIS_URL="${REDIS_URL}?ssl_cert_reqs=required"
  fi
fi

PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
RUN_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
BACKEND_IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/backend:latest"
FRONTEND_IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/frontend:latest"

say "Project: ${PROJECT_ID} (number ${PROJECT_NUMBER}), region: ${REGION}"

# ---------------------------------------------------------------- 1. APIs
say "Enabling APIs (run, sqladmin, artifactregistry, cloudbuild, secretmanager)"
gcloud services enable \
  run.googleapis.com sqladmin.googleapis.com artifactregistry.googleapis.com \
  cloudbuild.googleapis.com secretmanager.googleapis.com \
  --project "$PROJECT_ID"

# ------------------------------------------------- 2. Artifact Registry
say "Artifact Registry repo '${AR_REPO}'"
gcloud artifacts repositories describe "$AR_REPO" --location "$REGION" --project "$PROJECT_ID" >/dev/null 2>&1 \
  || gcloud artifacts repositories create "$AR_REPO" \
       --repository-format=docker --location "$REGION" --project "$PROJECT_ID"

# ------------------------------------------------------- 3. Cloud SQL
say "Cloud SQL instance '${SQL_INSTANCE}' (first creation takes ~10 min)"
if ! gcloud sql instances describe "$SQL_INSTANCE" --project "$PROJECT_ID" >/dev/null 2>&1; then
  gcloud sql instances create "$SQL_INSTANCE" \
    --database-version=POSTGRES_15 --edition=enterprise --tier=db-f1-micro \
    --storage-type=HDD --storage-size=10 \
    --region "$REGION" --project "$PROJECT_ID"
fi
CONN_NAME="$(gcloud sql instances describe "$SQL_INSTANCE" --project "$PROJECT_ID" --format='value(connectionName)')"
say "Cloud SQL connection name: ${CONN_NAME}"

# ------------------------------------------------------- 4. Secrets
secret_exists() { gcloud secrets describe "$1" --project "$PROJECT_ID" >/dev/null 2>&1; }
ensure_secret() {  # $1=name  $2=value — create, or add a version only if changed
  if secret_exists "$1"; then
    local current
    current="$(gcloud secrets versions access latest --secret "$1" --project "$PROJECT_ID" 2>/dev/null || true)"
    if [[ "$current" != "$2" ]]; then
      printf '%s' "$2" | gcloud secrets versions add "$1" --data-file=- --project "$PROJECT_ID" >/dev/null
    fi
  else
    printf '%s' "$2" | gcloud secrets create "$1" --replication-policy=automatic --data-file=- --project "$PROJECT_ID" >/dev/null
  fi
}

say "Secrets (SECRET_KEY, DB password, DATABASE_URL, REDIS_URL)"
if secret_exists aurora-db-password; then
  DB_PASS="$(gcloud secrets versions access latest --secret aurora-db-password --project "$PROJECT_ID")"
else
  DB_PASS="$(openssl rand -hex 24)"   # hex → never needs URL-encoding in the DSN
  ensure_secret aurora-db-password "$DB_PASS"
fi
secret_exists aurora-secret-key || ensure_secret aurora-secret-key "$(openssl rand -hex 32)"

# psycopg2/libpq route to the Cloud SQL unix socket via ?host=; the
# localhost in the authority part only satisfies URL validation.
DATABASE_URL="postgresql://${DB_USER}:${DB_PASS}@localhost/${DB_NAME}?host=/cloudsql/${CONN_NAME}"
ensure_secret aurora-database-url "$DATABASE_URL"
ensure_secret aurora-redis-url "$REDIS_URL"

say "IAM: Cloud Run runtime SA can read secrets + connect to Cloud SQL"
for s in aurora-db-password aurora-secret-key aurora-database-url aurora-redis-url; do
  gcloud secrets add-iam-policy-binding "$s" --project "$PROJECT_ID" \
    --member "serviceAccount:${RUN_SA}" --role roles/secretmanager.secretAccessor >/dev/null
done
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member "serviceAccount:${RUN_SA}" --role roles/cloudsql.client >/dev/null

# ------------------------------------------- 5. DB user + database
say "Database user '${DB_USER}' + database '${DB_NAME}'"
if gcloud sql users list --instance "$SQL_INSTANCE" --project "$PROJECT_ID" --format='value(name)' | grep -qx "$DB_USER"; then
  gcloud sql users set-password "$DB_USER" --instance "$SQL_INSTANCE" --password "$DB_PASS" --project "$PROJECT_ID"
else
  gcloud sql users create "$DB_USER" --instance "$SQL_INSTANCE" --password "$DB_PASS" --project "$PROJECT_ID"
fi
gcloud sql databases describe "$DB_NAME" --instance "$SQL_INSTANCE" --project "$PROJECT_ID" >/dev/null 2>&1 \
  || gcloud sql databases create "$DB_NAME" --instance "$SQL_INSTANCE" --project "$PROJECT_ID"

# ------------------------------------------------ 6. Backend image
say "Building backend image with Cloud Build"
gcloud builds submit "$REPO_ROOT/backend" --tag "$BACKEND_IMAGE" --project "$PROJECT_ID"

# --------------------------- 7. PostGIS via one-off Cloud Run job
# The backend image ships psql; a Cloud Run job with the Cloud SQL
# connector is the scripted way to run DDL without exposing a public IP.
say "Enabling PostGIS extension on '${DB_NAME}'"
gcloud run jobs deploy aurora-db-init \
  --image "$BACKEND_IMAGE" --region "$REGION" --project "$PROJECT_ID" \
  --set-cloudsql-instances "$CONN_NAME" \
  --set-secrets "PGPASSWORD=aurora-db-password:latest" \
  --command psql \
  --args "-h,/cloudsql/${CONN_NAME},-U,${DB_USER},-d,${DB_NAME},-c,CREATE EXTENSION IF NOT EXISTS postgis" \
  --max-retries 1 --task-timeout 300 >/dev/null
gcloud run jobs execute aurora-db-init --region "$REGION" --project "$PROJECT_ID" --wait

# ------------------------------------------------ 8. Backend service
# CORS gets a placeholder here; it is pinned to the real frontend URL in
# step 11 once that URL exists.
say "Deploying aurora-backend"
gcloud run deploy aurora-backend \
  --image "$BACKEND_IMAGE" --region "$REGION" --project "$PROJECT_ID" \
  --allow-unauthenticated \
  --add-cloudsql-instances "$CONN_NAME" \
  --set-secrets "DATABASE_URL=aurora-database-url:latest,SECRET_KEY=aurora-secret-key:latest,REDIS_URL=aurora-redis-url:latest" \
  --set-env-vars "ENVIRONMENT=production,DEBUG=false,CORS_ORIGINS=https://cors-placeholder.invalid" \
  --command sh \
  --args '-c,alembic upgrade head && python -m app.db.seed && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}' \
  --cpu 1 --memory 1Gi --timeout 300 --max-instances 3

BACKEND_URL="$(gcloud run services describe aurora-backend --region "$REGION" --project "$PROJECT_ID" --format='value(status.url)')"
say "Backend URL: ${BACKEND_URL}"

# ----------------------------------------------- 9. Frontend
say "Building frontend image (NEXT_PUBLIC_API_URL=${BACKEND_URL} baked in)"
gcloud builds submit "$REPO_ROOT/frontend" \
  --config "$REPO_ROOT/deploy/gcp/cloudbuild-frontend.yaml" \
  --substitutions "_IMAGE=${FRONTEND_IMAGE},_NEXT_PUBLIC_API_URL=${BACKEND_URL}" \
  --project "$PROJECT_ID"

say "Deploying aurora-frontend"
gcloud run deploy aurora-frontend \
  --image "$FRONTEND_IMAGE" --region "$REGION" --project "$PROJECT_ID" \
  --allow-unauthenticated \
  --cpu 1 --memory 512Mi --max-instances 3

FRONTEND_URL="$(gcloud run services describe aurora-frontend --region "$REGION" --project "$PROJECT_ID" --format='value(status.url)')"
say "Frontend URL: ${FRONTEND_URL}"

# ------------------------------------- 10. Celery worker + beat
# Cloud Run services must listen on $PORT, so a tiny stdlib HTTP server
# satisfies the TCP health probe while celery does the real work.
# ${PORT} below is expanded inside the container, not by this shell.
WORKER_CMD='python -m http.server ${PORT} --bind 0.0.0.0 & exec celery -A app.workers.celery_app worker --loglevel=info --concurrency=2'
BEAT_CMD='python -m http.server ${PORT} --bind 0.0.0.0 & exec celery -A app.workers.celery_app beat --loglevel=info'

say "Deploying aurora-worker (internal, always-on)"
gcloud run deploy aurora-worker \
  --image "$BACKEND_IMAGE" --region "$REGION" --project "$PROJECT_ID" \
  --no-allow-unauthenticated --ingress internal \
  --min-instances 1 --max-instances 1 --no-cpu-throttling \
  --add-cloudsql-instances "$CONN_NAME" \
  --set-secrets "DATABASE_URL=aurora-database-url:latest,SECRET_KEY=aurora-secret-key:latest,REDIS_URL=aurora-redis-url:latest" \
  --set-env-vars "ENVIRONMENT=production,DEBUG=false" \
  --command sh --args "-c,${WORKER_CMD}" \
  --cpu 1 --memory 1Gi

say "Deploying aurora-beat (internal, always-on, single instance)"
gcloud run deploy aurora-beat \
  --image "$BACKEND_IMAGE" --region "$REGION" --project "$PROJECT_ID" \
  --no-allow-unauthenticated --ingress internal \
  --min-instances 1 --max-instances 1 --no-cpu-throttling \
  --add-cloudsql-instances "$CONN_NAME" \
  --set-secrets "DATABASE_URL=aurora-database-url:latest,SECRET_KEY=aurora-secret-key:latest,REDIS_URL=aurora-redis-url:latest" \
  --set-env-vars "ENVIRONMENT=production,DEBUG=false" \
  --command sh --args "-c,${BEAT_CMD}" \
  --cpu 1 --memory 512Mi

# ------------------------------------------- 11. Pin backend CORS
say "Pinning backend CORS_ORIGINS to ${FRONTEND_URL}"
gcloud run services update aurora-backend --region "$REGION" --project "$PROJECT_ID" \
  --update-env-vars "CORS_ORIGINS=${FRONTEND_URL}"

# ------------------------------------------------ 12. Smoke tests
say "Smoke tests"
BACKEND_URL="$(gcloud run services describe aurora-backend --region "$REGION" --project "$PROJECT_ID" --format='value(status.url)')"

echo "-- backend /health (first hit may cold-start: migrate + seed, ~60s)"
HEALTH_OK=""
for attempt in 1 2 3; do
  if curl -fsS --max-time 180 "$BACKEND_URL/health"; then
    HEALTH_OK=1
    break
  fi
  echo "   retry ${attempt}..."
  sleep 15
done
[[ -n "$HEALTH_OK" ]] || die "backend /health never became reachable — check: gcloud run services logs read aurora-backend --region ${REGION}"
echo

echo "-- demo Admin login"
TOKEN="$(curl -fsS --max-time 60 -X POST "$BACKEND_URL/api/v1/auth/login" \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@aurora-nav.example.com","password":"admin123"}' \
  | python3 -c 'import sys, json; print(json.load(sys.stdin)["access_token"])')"
[[ -n "$TOKEN" ]] && echo "   login OK (JWT received)"

echo "-- navigation simulation (INS drift, 500m leg)"
curl -fsS --max-time 120 -X POST "$BACKEND_URL/api/v1/simulations/run/ins-drift" \
  -H "Authorization: Bearer ${TOKEN}" -H 'Content-Type: application/json' \
  -d '{"trajectory":{"start":[0,0],"end":[500,0],"speed":2.0,"dt":0.1},"imu_grade":"tactical"}' \
  | python3 -c 'import sys, json; d = json.load(sys.stdin); print("   simulation OK — result keys:", sorted(d.keys())[:6])'

echo "-- frontend"
FE_CODE="$(curl -fsS --max-time 120 -o /dev/null -w '%{http_code}' "$FRONTEND_URL/")"
echo "   frontend HTTP ${FE_CODE}"

echo "-- seeder log line"
gcloud run services logs read aurora-backend --region "$REGION" --project "$PROJECT_ID" --limit 100 2>/dev/null \
  | grep -i -m1 'seed' || echo "   (no seed line in recent logs — instance may have started earlier; login success above proves seeding)"

# ---------------------------------------------------------------- done
say "Deployment complete"
cat <<SUMMARY

  Frontend:  ${FRONTEND_URL}
  Backend:   ${BACKEND_URL}   (API docs: ${BACKEND_URL}/api/v1/docs)
  Login:     admin@aurora-nav.example.com / admin123

  Approx. monthly cost at idle (us-central1 list prices):
    aurora-worker  ~ \$50   (1 vCPU always-on)
    aurora-beat    ~ \$49   (1 vCPU always-on)
    Cloud SQL      ~ \$10   (db-f1-micro + 10GB HDD)
    frontend/backend ~ \$0  (scale to zero)
    ----------------------------------------
    total          ~ \$110/month

  Teardown: gcloud projects delete ${PROJECT_ID}
SUMMARY
