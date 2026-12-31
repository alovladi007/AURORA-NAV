#!/usr/bin/env bash
# Preview a chart offline or install a fresh release in a prepared namespace.
# See argocd/README.md for prerequisites and the original chart migration.
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
chart="$script_dir/helm/aurora-nav"
use_kind="${USE_KIND:-true}"
cluster="${CLUSTER_NAME:-aurora-nav}"
cluster_option=false
namespace="${NAMESPACE:-geoantilles}"
release=geoantilles
context=''
credentials=''
backend_image=''
frontend_image=''
api_origin=''
mode=''
values=()

usage() {
    cat <<'HELP'
Usage: ./k8s-deploy.sh [--render | --install] [options]

Default    Render with Helm locally. No cluster access or builds.
--install  Install a NEW release only. The pre-install hook migrates PostgreSQL.

Destination
  --namespace NAME       Prepared namespace (default geoantilles)
  --release NAME         Fresh Helm release (default geoantilles)
  --secret-name NAME     Override credentials.existingSecret from values
  --values FILE, -f FILE Local non-secret Helm override, repeatable

Local kind mode (default)
  --cluster-name NAME    Existing single-node kind cluster (default aurora-nav)
  --api-origin ORIGIN    Frontend build argument (default http://localhost:8000)
                         Install builds and loads the backend and frontend.

Existing cluster
  --no-kind              Use published images and supply at least one values file
  --context CONTEXT      Explicit kubeconfig context, required for install
  --backend-image REF    Registry/repository@sha256:<64 lowercase hex digits>
  --frontend-image REF   Registry/repository@sha256:<64 lowercase hex digits>

Provision PostgreSQL, Redis, storage and credentials first. No automatic
upgrades, namespace creation, secret creation or Istio installation.
Read argocd/README.md before moving from the earlier chart.
HELP
}

fail() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

require_tool() {
    command -v "$1" >/dev/null 2>&1 || fail "Missing executable $1"
}

require_value() {
    [[ -n "${2:-}" && ${2:-} != -* ]] || fail "Missing argument for $1"
}

while (( $# )); do
    case $1 in
        --render|--install)
            [[ -z $mode ]] || fail 'Choose one mode.'
            mode=$1
            ;;
        --no-kind) use_kind=false ;;
        --cluster-name|--namespace|--release|--secret-name|--values|-f|--api-origin|--context|--backend-image|--frontend-image)
            require_value "$@"
            case $1 in
                --cluster-name) cluster=$2; cluster_option=true ;;
                --namespace) namespace=$2 ;;
                --release) release=$2 ;;
                --secret-name) credentials=$2 ;;
                --values|-f)
                    [[ -f $2 && -r $2 ]] || fail "Expected a readable local values file at $2"
                    values+=(--values "$2")
                    ;;
                --api-origin) api_origin=$2 ;;
                --context) context=$2 ;;
                --backend-image) backend_image=$2 ;;
                --frontend-image) frontend_image=$2 ;;
            esac
            shift
            ;;
        --help|-h) usage; exit 0 ;;
        *) fail "Unknown option $1. See --help." ;;
    esac
    shift
done

if [[ -z $mode ]]; then
    mode=--render
fi
dns_label='^[a-z0-9]([-a-z0-9]*[a-z0-9])?$'
[[ $namespace =~ $dns_label && ${#namespace} -le 63 ]] || fail 'Invalid namespace.'
[[ $release =~ $dns_label && ${#release} -le 53 ]] || fail 'Invalid release name.'
if [[ -n $credentials ]]; then
    [[ $credentials =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ && ${#credentials} -le 253 ]] ||
        fail 'Invalid Secret name.'
fi
[[ $use_kind == true || $use_kind == false ]] || fail 'USE_KIND must be true or false.'

# Arguments after the site values deliberately pin what the script builds or
# verifies. A stale digest in an override must never win over this run's tag.
settings=(--namespace "$namespace")
if [[ $use_kind == true ]]; then
    [[ $cluster =~ $dns_label ]] || fail 'Invalid kind cluster name.'
    [[ -z $context && -z $backend_image && -z $frontend_image ]] ||
        fail 'Use --no-kind for a named context and published images.'
    context="kind-$cluster"
    api_origin=${api_origin:-http://localhost:8000}
    [[ $api_origin =~ ^https?://[A-Za-z0-9][A-Za-z0-9.-]*(:[0-9]{1,5})?$ ]] ||
        fail 'Supply an HTTP(S) origin without credentials, path or trailing slash.'
    settings+=(--values "$chart/values-dev.yaml")
    backend_repository=ghcr.io/alovladi007/aurora-nav/backend
    frontend_repository=ghcr.io/alovladi007/aurora-nav/frontend
    tag=local-preview
    if [[ $mode == --install ]]; then
        tag="local-$(date -u +%Y%m%d%H%M%S)-$$"
    fi
    image_settings=(
        --set-string global.imagePullPolicy=Never
        --set-string "backend.image.repository=$backend_repository"
        --set-string "frontend.image.repository=$frontend_repository"
        --set-string "backend.image.tag=$tag" --set-string backend.image.digest=
        --set-string "frontend.image.tag=$tag" --set-string frontend.image.digest=
    )
else
    [[ $cluster_option == false ]] || fail 'Use --context instead of --cluster-name with --no-kind.'
    [[ -z $api_origin ]] || fail 'Bake NEXT_PUBLIC_API_URL into the published frontend image.'
    [[ $mode == --render || -n $context ]] || fail 'Select the target explicitly with --context.'
    (( ${#values[@]} > 0 )) || fail 'Provide a reviewed site configuration with --values.'
    pinned='^[a-z0-9][a-z0-9._-]*(:[0-9]+)?(/[a-z0-9][a-z0-9._-]*)+@sha256:[a-f0-9]{64}$'
    [[ $backend_image =~ $pinned && $frontend_image =~ $pinned ]] ||
        fail 'Set --backend-image and --frontend-image to immutable registry references. See --help.'
    image_settings=(
        --set-string "backend.image.repository=${backend_image%@*}"
        --set-string "backend.image.digest=${backend_image##*@}"
        --set-string "frontend.image.repository=${frontend_image%@*}"
        --set-string "frontend.image.digest=${frontend_image##*@}"
    )
fi

if (( ${#values[@]} > 0 )); then
    settings+=("${values[@]}")
fi
settings+=("${image_settings[@]}")
if [[ -n $credentials ]]; then
    settings+=(--set-string "credentials.existingSecret=$credentials")
fi
require_tool helm

render_chart() {
    # Local rendering does not run migrations or validate the live cluster.
    HELM_NO_PLUGINS=1 KUBECONFIG=/dev/null helm template "$release" "$chart" "${settings[@]}"
}

if [[ $mode == --render ]]; then
    printf '%s\n' 'Preview only. Applying this YAML directly bypasses hook ordering.' >&2
    render_chart
    exit 0
fi

require_tool kubectl
if [[ $use_kind == true ]]; then
    require_tool docker
    require_tool kind
fi
render_chart >/dev/null
printf 'Preparing new release %s in %s on %s\n' "$release" "$namespace" "$context" >&2

# Use a prepared namespace. Avoid destructive in-place changes to the original
# unscoped chart, including on clusters where another tool manages the release.
kube=(kubectl --context "$context" --namespace "$namespace")
legacy=$("${kube[@]}" get deployment/backend-integrated deployment/frontend --ignore-not-found -o name)
current=$("${kube[@]}" get deployments -l app.kubernetes.io/name=aurora-nav -o name)
[[ -z $legacy && -z $current ]] ||
    fail 'An existing application occupies this namespace. Review migration and use a fresh namespace.'

if [[ $use_kind == true ]]; then
    docker build --tag "$backend_repository:$tag" "$script_dir/backend"
    docker build --build-arg "NEXT_PUBLIC_API_URL=$api_origin" \
        --tag "$frontend_repository:$tag" "$script_dir/frontend"
    kind load docker-image "$backend_repository:$tag" "$frontend_repository:$tag" --name "$cluster"
fi

# Helm refuses an existing release. Never infer upgrade intent from a name match.
helm install "$release" "$chart" --kube-context "$context" "${settings[@]}" --wait --timeout 12m
printf 'Ready in %s. Services and health endpoints are listed in the chart notes.\n' "$namespace"
