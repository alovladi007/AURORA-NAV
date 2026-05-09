#!/bin/bash
# AURORA-NAV Kubernetes Deployment Script
# Deploys the platform to Kubernetes (local kind cluster or existing cluster)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLUSTER_NAME="${CLUSTER_NAME:-aurora-nav}"
NAMESPACE="${NAMESPACE:-aurora-nav}"
USE_KIND="${USE_KIND:-true}"

echo "========================================="
echo "AURORA-NAV Kubernetes Deployment"
echo "========================================="
echo ""

# Color codes
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${GREEN}✓${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}⚠${NC} $1"
}

log_error() {
    echo -e "${RED}✗${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    echo "Checking prerequisites..."

    local missing=()

    command -v kubectl >/dev/null 2>&1 || missing+=("kubectl")
    command -v helm >/dev/null 2>&1 || missing+=("helm")

    if [ "$USE_KIND" = "true" ]; then
        command -v kind >/dev/null 2>&1 || missing+=("kind")
        command -v docker >/dev/null 2>&1 || missing+=("docker")
    fi

    if [ ${#missing[@]} -gt 0 ]; then
        log_error "Missing required tools: ${missing[*]}"
        echo ""
        echo "Install instructions:"
        echo "  kubectl: https://kubernetes.io/docs/tasks/tools/"
        echo "  helm: https://helm.sh/docs/intro/install/"
        echo "  kind: https://kind.sigs.k8s.io/docs/user/quick-start/#installation"
        echo "  docker: https://docs.docker.com/get-docker/"
        exit 1
    fi

    log_info "All prerequisites met"
}

# Create kind cluster
create_kind_cluster() {
    if [ "$USE_KIND" != "true" ]; then
        log_info "Skipping kind cluster creation (using existing cluster)"
        return
    fi

    echo ""
    echo "Creating kind cluster..."

    if kind get clusters | grep -q "^${CLUSTER_NAME}$"; then
        log_warn "Cluster '${CLUSTER_NAME}' already exists"
        read -p "Delete and recreate? (y/N): " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            kind delete cluster --name "${CLUSTER_NAME}"
        else
            log_info "Using existing cluster"
            return
        fi
    fi

    cat <<EOF | kind create cluster --name "${CLUSTER_NAME}" --config=-
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
- role: control-plane
  kubeadmConfigPatches:
  - |
    kind: InitConfiguration
    nodeRegistration:
      kubeletExtraArgs:
        node-labels: "ingress-ready=true"
  extraPortMappings:
  - containerPort: 80
    hostPort: 80
    protocol: TCP
  - containerPort: 443
    hostPort: 443
    protocol: TCP
  - containerPort: 30000
    hostPort: 3000
    protocol: TCP
  - containerPort: 30001
    hostPort: 8000
    protocol: TCP
- role: worker
  extraMounts:
  - hostPath: /var/run/docker.sock
    containerPath: /var/run/docker.sock
- role: worker
EOF

    log_info "Kind cluster created"

    # Set kubectl context
    kubectl cluster-info --context "kind-${CLUSTER_NAME}"
}

# Install Istio
install_istio() {
    echo ""
    echo "Installing Istio service mesh..."

    if kubectl get namespace istio-system >/dev/null 2>&1; then
        log_warn "Istio already installed"
        return
    fi

    # Check if istioctl is available
    if ! command -v istioctl >/dev/null 2>&1; then
        log_warn "istioctl not found, downloading..."
        curl -L https://istio.io/downloadIstio | ISTIO_VERSION=1.19.0 sh -
        export PATH=$PWD/istio-1.19.0/bin:$PATH
    fi

    # Install Istio
    istioctl install --set profile=demo -y

    # Enable sidecar injection for aurora-nav namespace
    kubectl label namespace ${NAMESPACE} istio-injection=enabled --overwrite

    log_info "Istio installed"
}

# Build and load Docker images (for kind)
build_and_load_images() {
    if [ "$USE_KIND" != "true" ]; then
        log_info "Skipping image build (not using kind)"
        return
    fi

    echo ""
    echo "Building and loading Docker images..."

    # Build backend image
    log_info "Building backend image..."
    docker build -t aurora-nav/backend:1.0.0 ./backend
    kind load docker-image aurora-nav/backend:1.0.0 --name "${CLUSTER_NAME}"

    # Build frontend image
    log_info "Building frontend image..."
    docker build -t aurora-nav/frontend:1.0.0 ./frontend
    kind load docker-image aurora-nav/frontend:1.0.0 --name "${CLUSTER_NAME}"

    # Build microservices
    for service in auth navigation simulation analytics; do
        log_info "Building ${service}-service image..."
        docker build -t aurora-nav/${service}-service:1.0.0 \
            -f services/${service}-service/Dockerfile .
        kind load docker-image aurora-nav/${service}-service:1.0.0 --name "${CLUSTER_NAME}"
    done

    log_info "All images built and loaded"
}

# Create namespace
create_namespace() {
    echo ""
    echo "Creating namespace..."

    if kubectl get namespace ${NAMESPACE} >/dev/null 2>&1; then
        log_warn "Namespace '${NAMESPACE}' already exists"
    else
        kubectl create namespace ${NAMESPACE}
        kubectl label namespace ${NAMESPACE} istio-injection=enabled
        log_info "Namespace created"
    fi
}

# Deploy with Helm
deploy_helm() {
    echo ""
    echo "Deploying AURORA-NAV with Helm..."

    cd "${SCRIPT_DIR}/helm/aurora-nav"

    # Update Helm dependencies
    log_info "Updating Helm dependencies..."
    helm dependency update

    # Install or upgrade
    if helm list -n ${NAMESPACE} | grep -q aurora-nav; then
        log_info "Upgrading existing release..."
        helm upgrade aurora-nav . -n ${NAMESPACE} \
            --set global.imagePullPolicy=IfNotPresent \
            --set istio.enabled=true \
            --wait \
            --timeout=10m
    else
        log_info "Installing new release..."
        helm install aurora-nav . -n ${NAMESPACE} \
            --set global.imagePullPolicy=IfNotPresent \
            --set istio.enabled=true \
            --wait \
            --timeout=10m
    fi

    log_info "Helm deployment complete"
}

# Wait for pods to be ready
wait_for_pods() {
    echo ""
    echo "Waiting for pods to be ready..."

    kubectl wait --for=condition=ready pod \
        -l app=backend-integrated \
        -n ${NAMESPACE} \
        --timeout=300s

    kubectl wait --for=condition=ready pod \
        -l app=frontend \
        -n ${NAMESPACE} \
        --timeout=300s

    log_info "All pods ready"
}

# Display access information
show_access_info() {
    echo ""
    echo "========================================="
    echo "AURORA-NAV Deployed Successfully! 🎉"
    echo "========================================="
    echo ""

    if [ "$USE_KIND" = "true" ]; then
        echo "Access the application:"
        echo "  Frontend: http://localhost:3000"
        echo "  Backend API: http://localhost:8000/docs"
        echo ""
        echo "Port forwarding (run in separate terminals):"
        echo "  kubectl port-forward -n ${NAMESPACE} svc/frontend 3000:3000"
        echo "  kubectl port-forward -n ${NAMESPACE} svc/backend-integrated 8000:8000"
    else
        echo "Get service URLs:"
        echo "  kubectl get svc -n ${NAMESPACE}"
    fi

    echo ""
    echo "Useful commands:"
    echo "  # View all pods"
    echo "  kubectl get pods -n ${NAMESPACE}"
    echo ""
    echo "  # View logs"
    echo "  kubectl logs -n ${NAMESPACE} -l app=backend-integrated -f"
    echo ""
    echo "  # Access Istio dashboard (Kiali)"
    echo "  kubectl port-forward -n istio-system svc/kiali 20001:20001"
    echo "  # Then open: http://localhost:20001"
    echo ""
    echo "  # View Helm release"
    echo "  helm list -n ${NAMESPACE}"
    echo "  helm status aurora-nav -n ${NAMESPACE}"
    echo ""
    echo "To delete:"
    echo "  helm uninstall aurora-nav -n ${NAMESPACE}"
    if [ "$USE_KIND" = "true" ]; then
        echo "  kind delete cluster --name ${CLUSTER_NAME}"
    fi
    echo ""
}

# Main execution
main() {
    check_prerequisites
    create_kind_cluster
    create_namespace
    install_istio
    build_and_load_images
    deploy_helm
    wait_for_pods
    show_access_info
}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --no-kind)
            USE_KIND=false
            shift
            ;;
        --cluster-name)
            CLUSTER_NAME="$2"
            shift 2
            ;;
        --namespace)
            NAMESPACE="$2"
            shift 2
            ;;
        -h|--help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --no-kind          Use existing Kubernetes cluster instead of kind"
            echo "  --cluster-name     Kind cluster name (default: aurora-nav)"
            echo "  --namespace        Kubernetes namespace (default: aurora-nav)"
            echo "  -h, --help         Show this help message"
            exit 0
            ;;
        *)
            log_error "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

main
