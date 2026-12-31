#!/usr/bin/env bash
# Cloud Run with two public web services and internal Celery worker and beat.
# Review docs/deployment-hardening.md before using this with a billable project.
set +x
set -euo pipefail
umask 077
export CLOUDSDK_CORE_LOG_HTTP=false

say() { printf '\n==> %s\n' "$*"; }
die() { printf 'Deployment stopped. %s\n' "$*" >&2; exit 1; }

for tool in gcloud openssl python3 curl mktemp grep sed; do
    command -v "$tool" >/dev/null || die "Missing $tool."
done
REDIS_INPUT=${REDIS_URL:-}
unset REDIS_URL
PROJECT_ID=${PROJECT_ID:-$(gcloud config get-value project)}
REGION=${REGION:-us-central1}
[[ $PROJECT_ID =~ ^[a-z][a-z0-9-]{4,28}[a-z0-9]$ ]] || die "Choose a Google Cloud project ID."
[[ $REGION =~ ^[a-z]+-[a-z]+[0-9]+$ ]] || die "Check the Cloud Run region."
AR_REPO=aurora-nav
SQL_INSTANCE=aurora-nav-pg
DB_NAME=aurora
DB_USER=aurora
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
[[ -f "$REPO_ROOT/backend/pyproject.toml" ]] || die "Cannot locate the backend."
PRIVATE_DIR=$(mktemp -d)
trap 'rm -rf -- "$PRIVATE_DIR"' EXIT

# Keep credentials out of command arguments and builds. Read only from stdin.
redis_url() {
    python3 -c '
import sys
from urllib.parse import parse_qs, urlsplit

value = sys.stdin.read()
try:
    parsed = urlsplit(value)
    tls = parse_qs(parsed.query, keep_blank_values=True).get("ssl_cert_reqs")
    if (parsed.scheme != "rediss" or not parsed.hostname or parsed.port == 0 or parsed.fragment
            or any(c.isspace() for c in value) or tls not in (None, ["required"])):
        raise ValueError
    if tls is None:
        if sys.argv[1] == "existing":
            raise ValueError
        value = parsed._replace(query=(parsed.query + "&" if parsed.query else "") +
                                "ssl_cert_reqs=required").geturl()
except ValueError:
    sys.exit("Redis requires a valid rediss URL and certificate verification.")
if sys.argv[1] == "new":
    sys.stdout.write(value)
' "$1"
}

# Query the inventory first. A permissions or connectivity error must stop the
# script, never select the first-install branch.
inventory() {
    gcloud "$@" --project "$PROJECT_ID" --format='value(name)' | sed 's#^.*/##'
}
create_secret() {
    gcloud secrets create "$1" --replication-policy=automatic --data-file=- \
        --project "$PROJECT_ID" >/dev/null
}
service_url() {
    local url
    url=$(gcloud run services describe "$1" --region "$REGION" --project "$PROJECT_ID" \
        --format='value(status.url)') || die "Cannot read Cloud Run URL for $1."
    [[ $url =~ ^https://[a-zA-Z0-9.-]+$ ]] || die "Invalid Cloud Run URL for $1."
    printf '%s' "$url"
}

PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
[[ $PROJECT_NUMBER =~ ^[0-9]+$ ]] || die "Project number unavailable."
RUN_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
VERSION="deploy-$(date -u +%Y%m%d%H%M%S)-$$"
BACKEND_IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/backend:${VERSION}"
FRONTEND_IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/frontend:${VERSION}"
say "Project $PROJECT_ID, region $REGION, version $VERSION"
printf 'This changes IAM and billable resources, and publishes the web app and API.\n'
confirmation=${AURORA_CONFIRM_PROJECT:-}
if [[ -z $confirmation && -t 0 ]]; then
    read -r -p 'Confirm by entering the project ID ' confirmation
fi
[[ $confirmation == "$PROJECT_ID" ]] || die "Project confirmation missing or incorrect."

gcloud services enable run.googleapis.com sqladmin.googleapis.com artifactregistry.googleapis.com \
    cloudbuild.googleapis.com secretmanager.googleapis.com --project "$PROJECT_ID"

INSTANCES=$(inventory sql instances list)
SECRETS=$(inventory secrets list)
SERVICES=$(gcloud run services list --region "$REGION" --project "$PROJECT_ID" \
    --format='value(metadata.name)')
REPOSITORIES=$(inventory artifacts repositories list --location "$REGION")
REQUIRED=(aurora-db-password aurora-secret-key aurora-database-url aurora-redis-url)
if grep -Fxq "$SQL_INSTANCE" <<< "$INSTANCES"; then
    say "Checking existing database and credentials"
    for secret in "${REQUIRED[@]}"; do
        grep -Fxq "$secret" <<< "$SECRETS" || die "Recover the missing $secret before upgrading."
        state=$(gcloud secrets versions describe latest --secret "$secret" --project "$PROJECT_ID" \
            --format='value(state)')
        [[ $state == ENABLED ]] || die "The latest $secret version is unavailable."
    done
    users=$(inventory sql users list --instance "$SQL_INSTANCE")
    databases=$(inventory sql databases list --instance "$SQL_INSTANCE")
    grep -Fxq "$DB_USER" <<< "$users" || die "Existing database user is missing."
    grep -Fxq "$DB_NAME" <<< "$databases" || die "Existing database is missing."
    gcloud secrets versions access latest --secret aurora-redis-url --project "$PROJECT_ID" \
        --out-file="$PRIVATE_DIR/redis-url" >/dev/null
    redis_url existing < "$PRIVATE_DIR/redis-url"
    rm -f "$PRIVATE_DIR/redis-url"
    if [[ -n $REDIS_INPUT ]]; then
        say "Reusing aurora-redis-url. REDIS_URL applies only on the first installation."
    fi
else
    for secret in "${REQUIRED[@]}"; do
        if grep -Fxq "$secret" <<< "$SECRETS"; then
            die "Recover the missing Cloud SQL instance before touching existing secrets."
        fi
    done
    if grep -Eq '^aurora-(backend|worker|beat|frontend)$' <<< "$SERVICES"; then
        die "Cloud Run workloads already exist. Review the missing database and credentials."
    fi
    if [[ -z $REDIS_INPUT && -t 0 ]]; then
        read -rs -p 'Managed Redis TLS URL (rediss) ' REDIS_INPUT
        printf '\n'
    fi
    REDIS_INPUT=$(printf '%s' "$REDIS_INPUT" | redis_url new)
    say "Creating PostgreSQL and initial credentials"
    gcloud sql instances create "$SQL_INSTANCE" \
        --database-version=POSTGRES_15 --edition=enterprise --tier=db-f1-micro \
        --storage-type=HDD --storage-size=10 --region "$REGION" --project "$PROJECT_ID"
    connection=$(gcloud sql instances describe "$SQL_INSTANCE" --project "$PROJECT_ID" \
        --format='value(connectionName)')
    [[ -n $connection ]] || die "Missing Cloud SQL connection name."
    db_pass=$(openssl rand -hex 32)
    signing=$(openssl rand -hex 32)
    [[ ${#db_pass} == 64 && ${#signing} == 64 ]] || die "Credential generation failed."
    printf '%s' "$db_pass" | create_secret aurora-db-password
    printf '%s' "$signing" | create_secret aurora-secret-key
    printf 'postgresql://%s:%s@localhost/%s?host=/cloudsql/%s' \
        "$DB_USER" "$db_pass" "$DB_NAME" "$connection" | create_secret aurora-database-url
    printf '%s' "$REDIS_INPUT" | create_secret aurora-redis-url
    printf '{"--password":"%s"}\n' "$db_pass" > "$PRIVATE_DIR/password.json"
    gcloud sql users create "$DB_USER" --instance "$SQL_INSTANCE" --project "$PROJECT_ID" \
        --flags-file="$PRIVATE_DIR/password.json"
    rm -f "$PRIVATE_DIR/password.json"
    unset db_pass signing
    gcloud sql databases create "$DB_NAME" --instance "$SQL_INSTANCE" --project "$PROJECT_ID"
fi
unset REDIS_INPUT

CONN_NAME=$(gcloud sql instances describe "$SQL_INSTANCE" --project "$PROJECT_ID" \
    --format='value(connectionName)')
[[ $CONN_NAME == "$PROJECT_ID:$REGION:$SQL_INSTANCE" ]] || die "Cloud SQL project or region mismatch."
if ! grep -Fxq "$AR_REPO" <<< "$REPOSITORIES"; then
    gcloud artifacts repositories create "$AR_REPO" --repository-format=docker \
        --location "$REGION" --project "$PROJECT_ID"
fi
say "Configuring Cloud SQL and secret access for the runtime account"
for secret in "${REQUIRED[@]}"; do
    gcloud secrets add-iam-policy-binding "$secret" --project "$PROJECT_ID" \
        --member "serviceAccount:${RUN_SA}" --role roles/secretmanager.secretAccessor >/dev/null
done
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member "serviceAccount:${RUN_SA}" --role roles/cloudsql.client >/dev/null

# Cloud Build uploads source before Docker applies .dockerignore.
cat > "$PRIVATE_DIR/cloudignore" <<'IGNORE'
.git
.env
.env.*
*.pem
*.key
.venv
venv
node_modules
.next
__pycache__
.pytest_cache
.ruff_cache
uploads
IGNORE

say "Building backend image"
gcloud builds submit "$REPO_ROOT/backend" --tag "$BACKEND_IMAGE" \
    --ignore-file "$PRIVATE_DIR/cloudignore" --project "$PROJECT_ID"

# No schema writes in autoscaling service startup. Stop before promotion on any
# failure, including a database still carrying active development accounts.
APP_SECRETS="DATABASE_URL=aurora-database-url:latest,SECRET_KEY=aurora-secret-key:latest,REDIS_URL=aurora-redis-url:latest"
MIGRATE_CMD=$(cat <<'SH'
if [ "$DATABASE_URL" != "postgresql://$PGUSER:$PGPASSWORD@localhost/$PGDATABASE?host=$PGHOST" ]; then
    echo "Database secrets do not match the chosen Cloud SQL instance" >&2
    exit 1
fi
psql -X -w -v ON_ERROR_STOP=1 -c 'CREATE EXTENSION IF NOT EXISTS postgis'
alembic upgrade head
psql -X -w -v ON_ERROR_STOP=1 -f - <<'SQL'
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM public.users WHERE is_active AND lower(email) IN
    ('admin@aurora-nav.example.com','researcher@aurora-nav.example.com','operator@aurora-nav.example.com'))
  THEN RAISE EXCEPTION 'Active development accounts require administrator review';
  END IF;
END $$;
SQL
SH
)
say "Running the Cloud SQL migration job"
gcloud run jobs deploy aurora-db-init --project "$PROJECT_ID" --region "$REGION" \
    --image "$BACKEND_IMAGE" --set-cloudsql-instances "$CONN_NAME" \
    --set-secrets "PGPASSWORD=aurora-db-password:latest,$APP_SECRETS" \
    --set-env-vars "PGHOST=/cloudsql/$CONN_NAME,PGUSER=$DB_USER,PGDATABASE=$DB_NAME,ENVIRONMENT=production,DEBUG=false" \
    --command sh --args "^|^-ec|$MIGRATE_CMD" --tasks 1 --parallelism 1 --max-retries 0 --task-timeout 600
gcloud run jobs execute aurora-db-init --project "$PROJECT_ID" --region "$REGION" --wait

FRONTEND_ORIGIN=https://cors-placeholder.invalid
if grep -Fxq aurora-frontend <<< "$SERVICES"; then
    FRONTEND_ORIGIN=$(service_url aurora-frontend)
fi
say "Deploying backend"
gcloud run deploy aurora-backend --project "$PROJECT_ID" --region "$REGION" \
    --image "$BACKEND_IMAGE" --allow-unauthenticated --add-cloudsql-instances "$CONN_NAME" \
    --set-secrets "$APP_SECRETS" \
    --set-env-vars "ENVIRONMENT=production,DEBUG=false,CORS_ORIGINS=$FRONTEND_ORIGIN" \
    --command sh --args='-ec,exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}' \
    --cpu 1 --memory 1Gi --timeout 300 --max-instances 3
BACKEND_URL=$(service_url aurora-backend)

say "Building frontend with API origin $BACKEND_URL"
gcloud builds submit "$REPO_ROOT/frontend" --ignore-file "$PRIVATE_DIR/cloudignore" \
    --config "$REPO_ROOT/deploy/gcp/cloudbuild-frontend.yaml" \
    --substitutions "_IMAGE=${FRONTEND_IMAGE},_NEXT_PUBLIC_API_URL=${BACKEND_URL}" \
    --project "$PROJECT_ID"
gcloud run deploy aurora-frontend --region "$REGION" --project "$PROJECT_ID" \
    --image "$FRONTEND_IMAGE" --allow-unauthenticated --cpu 1 --memory 512Mi --max-instances 3
FRONTEND_URL=$(service_url aurora-frontend)

# The internal TCP probe sees only an empty directory, never application files.
PROBE='empty=$(mktemp -d); python -m http.server "${PORT}" --bind 0.0.0.0 --directory "$empty" &'
WORKER_CMD="$PROBE exec celery -A app.workers.celery_app worker --loglevel=info --concurrency=2"
BEAT_CMD="$PROBE exec celery -A app.workers.celery_app beat --loglevel=info --schedule=/tmp/celerybeat-schedule"
for service in worker beat; do
    if [[ $service == worker ]]; then
        command_line=$WORKER_CMD
        memory=1Gi
    else
        command_line=$BEAT_CMD
        memory=512Mi
    fi
    say "Deploying internal $service"
    gcloud run deploy "aurora-$service" --region "$REGION" --project "$PROJECT_ID" \
        --image "$BACKEND_IMAGE" --no-allow-unauthenticated --ingress internal \
        --min-instances 1 --max-instances 1 --no-cpu-throttling \
        --add-cloudsql-instances "$CONN_NAME" --set-secrets "$APP_SECRETS" \
        --set-env-vars "ENVIRONMENT=production,DEBUG=false" --command sh \
        --args="-ec,$command_line" --cpu 1 --memory "$memory"
done
if [[ $FRONTEND_ORIGIN != "$FRONTEND_URL" ]]; then
    gcloud run services update aurora-backend --region "$REGION" --project "$PROJECT_ID" \
        --update-env-vars "CORS_ORIGINS=$FRONTEND_URL"
fi

say "Checking readiness and frontend response"
curl -fsS --retry 3 --max-time 90 "$BACKEND_URL/ready" | python3 -c '
import json, sys
if json.load(sys.stdin).get("status") != "ready":
    sys.exit("Backend failed readiness check")
'
code=$(curl -fsS --retry 3 --max-time 90 -o /dev/null -w '%{http_code}' "$FRONTEND_URL/")
[[ $code == 200 ]] || die "Unexpected frontend HTTP status $code."
printf 'Web checks passed. Frontend %s  Backend %s\n' "$FRONTEND_URL" "$BACKEND_URL"
