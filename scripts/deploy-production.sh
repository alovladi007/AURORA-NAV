#!/usr/bin/env bash
# Deploy the modular monolith with the plain manifests under k8s/.
# See docs/deployment-hardening.md before running this against a live cluster.
set +x
set -euo pipefail
umask 077

die() { printf 'Deployment stopped. %s\n' "$*" >&2; exit 1; }
cluster() { kubectl --context "$KUBE_CONTEXT" "$@"; }
valid_host() {
    local label='[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?'
    [[ $1 =~ ^$label(\.$label)+$ && ${#1} -le 253 && $1 != example.com && $1 != *.example.com ]]
}

cd "$(dirname "$0")/.."
NAMESPACE=aurora-nav
DOMAIN=${DOMAIN:?Set DOMAIN to the frontend hostname}
API_DOMAIN=${API_DOMAIN:-api.$DOMAIN}
DOCKER_REGISTRY=${DOCKER_REGISTRY:-docker.io}
DOCKER_USERNAME=${DOCKER_USERNAME:?Set DOCKER_USERNAME to your registry namespace}
VERSION=${VERSION:-deploy-$(date -u +%Y%m%d%H%M%S)-$$}
valid_host "$DOMAIN" && valid_host "$API_DOMAIN" && [[ $DOMAIN != "$API_DOMAIN" ]] \
    || die "Use distinct DNS hostnames without schemes or placeholder domains."
[[ $DOCKER_REGISTRY =~ ^[a-z0-9.-]+(:[0-9]+)?$ && $DOCKER_USERNAME =~ ^[a-z0-9][a-z0-9._-]*$ ]] \
    || die "Invalid registry or registry namespace."
[[ $VERSION =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}$ && $VERSION != latest ]] \
    || die "Choose a concrete image version."
BACKEND_IMAGE="$DOCKER_REGISTRY/$DOCKER_USERNAME/aurora-backend:$VERSION"
FRONTEND_IMAGE="$DOCKER_REGISTRY/$DOCKER_USERNAME/aurora-frontend:$VERSION"

for tool in docker kubectl openssl grep sed mktemp; do
    command -v "$tool" >/dev/null || die "Missing $tool."
done
KUBE_CONTEXT=$(kubectl config current-context)
[[ -n $KUBE_CONTEXT ]] || die "No Kubernetes context selected."
printf 'Target %s / %s\nImages %s and %s\nWeb https://%s and https://%s\n' \
    "$KUBE_CONTEXT" "$NAMESPACE" "$BACKEND_IMAGE" "$FRONTEND_IMAGE" "$DOMAIN" "$API_DOMAIN"
read -r -p 'Continue with deployment? (yes/no) ' confirm
[[ $confirm == yes ]] || die "Cancelled."
cluster cluster-info >/dev/null

# Bootstrap once. Only key names leave the existing Secret. Never turn a failed
# lookup, an incomplete Secret or retained database storage into a password reset.
ensure_secrets() {
    local keys key existing password signing
    keys=$(cluster get secret aurora-secrets -n "$NAMESPACE" --ignore-not-found \
        -o 'go-template={{.metadata.name}}{{"\n"}}{{range $k,$v := .data}}{{if $v}}{{$k}}{{"\n"}}{{end}}{{end}}')
    existing=$(cluster get statefulset/aurora-postgres pvc/postgres-storage-aurora-postgres-0 \
        statefulset/aurora-redis deployment/aurora-backend deployment/aurora-frontend \
        deployment/aurora-celery-worker -n "$NAMESPACE" --ignore-not-found -o name)
    if [[ -n $keys ]]; then
        for key in secret-key postgres-password database-url; do
            grep -Fxq "$key" <<< "$keys" || die "The existing aurora-secrets lacks $key."
        done
        if [[ -n $existing && $existing != *"/postgres-storage-aurora-postgres-0"* ]]; then
            die "Existing workloads lack the expected PostgreSQL volume. Review recovery first."
        fi
        return
    fi
    [[ -z $existing ]] || die "Restore the original aurora-secrets before upgrading existing resources."
    password=$(openssl rand -hex 32)
    signing=$(openssl rand -hex 32)
    [[ ${#password} == 64 && ${#signing} == 64 ]] || die "Failed to generate credentials."
    # Never place secret material in process arguments or a last-applied annotation.
    printf '%s' "$signing" > "$PRIVATE_DIR/secret-key"
    printf '%s' "$password" > "$PRIVATE_DIR/postgres-password"
    printf 'postgresql://aurora:%s@aurora-postgres:5432/aurora_nav' "$password" > "$PRIVATE_DIR/database-url"
    cluster create secret generic aurora-secrets -n "$NAMESPACE" \
        --from-file="$PRIVATE_DIR/secret-key" --from-file="$PRIVATE_DIR/postgres-password" \
        --from-file="$PRIVATE_DIR/database-url"
    rm -f "$PRIVATE_DIR/secret-key" "$PRIVATE_DIR/postgres-password" "$PRIVATE_DIR/database-url"
}

PRIVATE_DIR=$(mktemp -d)
trap 'rm -rf -- "$PRIVATE_DIR"' EXIT
cluster apply -f k8s/namespace.yaml
ensure_secrets

# Next.js embeds the API origin in the browser bundle during this build.
docker build -t "$BACKEND_IMAGE" ./backend
docker build --build-arg "NEXT_PUBLIC_API_URL=https://$API_DOMAIN" -t "$FRONTEND_IMAGE" ./frontend
docker push "$BACKEND_IMAGE"
docker push "$FRONTEND_IMAGE"

cluster apply -f k8s/service.yaml
cluster apply -f k8s/statefulset-postgres.yaml
for service in aurora-postgres aurora-redis; do
    cluster rollout status "statefulset/$service" -n "$NAMESPACE" --timeout=5m
done

# A fixed job name blocks concurrent schema writers. Keep failed jobs for diagnostics.
cluster create -f - <<YAML
apiVersion: batch/v1
kind: Job
metadata:
  name: aurora-migrate
  namespace: $NAMESPACE
spec:
  backoffLimit: 0
  activeDeadlineSeconds: 300
  ttlSecondsAfterFinished: 3600
  template:
    spec:
      automountServiceAccountToken: false
      restartPolicy: Never
      containers:
      - name: migrate
        image: $BACKEND_IMAGE
        imagePullPolicy: Always
        command: ["sh", "-ec"]
        args:
        - |
          if [ "\$DATABASE_URL" != "postgresql://aurora:\$POSTGRES_PASSWORD@aurora-postgres:5432/aurora_nav" ]; then
              echo "Database secret does not match this StatefulSet" >&2
              exit 1
          fi
          exec alembic upgrade head
        env:
        - name: DATABASE_URL
          valueFrom:
            secretKeyRef: {name: aurora-secrets, key: database-url}
        - name: SECRET_KEY
          valueFrom:
            secretKeyRef: {name: aurora-secrets, key: secret-key}
        - name: POSTGRES_PASSWORD
          valueFrom:
            secretKeyRef: {name: aurora-secrets, key: postgres-password}
        - {name: ENVIRONMENT, value: production}
        - {name: DEBUG, value: "false"}
YAML
cluster wait -n "$NAMESPACE" --for=condition=complete job/aurora-migrate --timeout=330s
cluster delete job aurora-migrate -n "$NAMESPACE" --wait=true

# Refuse promotion of databases still carrying active development accounts.
cluster exec -i -n "$NAMESPACE" aurora-postgres-0 -c postgres -- \
    psql -X -w -v ON_ERROR_STOP=1 -U aurora -d aurora_nav -f - <<'SQL'
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM public.users WHERE is_active AND lower(email) IN
    ('admin@aurora-nav.example.com','researcher@aurora-nav.example.com','operator@aurora-nav.example.com'))
  THEN RAISE EXCEPTION 'Active development accounts require administrator review';
  END IF;
END $$;
SQL

render_hosts() {
    sed -e "s|api\\.aurora-nav\\.example\\.com|$API_DOMAIN|g" \
        -e "s|aurora-nav\\.example\\.com|$DOMAIN|g" "$1"
}
render_hosts k8s/configmap.yaml | cluster apply -f -
render_hosts k8s/deployment.yaml | sed \
    -e "s|image: aurora-backend:latest|image: $BACKEND_IMAGE|g" \
    -e "s|image: aurora-frontend:latest|image: $FRONTEND_IMAGE|g" > "$PRIVATE_DIR/workloads.yaml"
[[ $(grep -Fc "image: $BACKEND_IMAGE" "$PRIVATE_DIR/workloads.yaml") == 2 && \
   $(grep -Fc "image: $FRONTEND_IMAGE" "$PRIVATE_DIR/workloads.yaml") == 1 ]] \
   || die "Workload image placeholders have changed."
cluster apply -f "$PRIVATE_DIR/workloads.yaml"
for deployment in aurora-backend aurora-frontend aurora-celery-worker; do
    cluster rollout status "deployment/$deployment" -n "$NAMESPACE" --timeout=5m
done
cluster apply -f k8s/hpa.yaml
render_hosts k8s/ingress.yaml | cluster apply -f -
cluster get ingress aurora-ingress -n "$NAMESPACE"
printf 'Workloads rolled out. Verify DNS, TLS, https://%s/ready and https://%s/ before release.\n' "$API_DOMAIN" "$DOMAIN"
