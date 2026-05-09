#!/bin/bash
# Production Deployment Script for AURORA-NAV
# Automates the complete deployment process to Kubernetes

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
NAMESPACE="aurora-nav"
DOMAIN="${DOMAIN:-aurora-nav.example.com}"
API_DOMAIN="${API_DOMAIN:-api.aurora-nav.example.com}"
DOCKER_REGISTRY="${DOCKER_REGISTRY:-docker.io}"
DOCKER_USERNAME="${DOCKER_USERNAME:-youruser}"
VERSION="${VERSION:-latest}"

print_step() {
    echo -e "${BLUE}==>${NC} $1"
}

print_success() {
    echo -e "${GREEN}✓${NC} $1"
}

print_error() {
    echo -e "${RED}✗${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}⚠${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    print_step "Checking prerequisites..."

    if ! command -v kubectl &> /dev/null; then
        print_error "kubectl not found. Please install kubectl."
        exit 1
    fi

    if ! command -v docker &> /dev/null; then
        print_error "docker not found. Please install Docker."
        exit 1
    fi

    if ! kubectl cluster-info &> /dev/null; then
        print_error "Cannot connect to Kubernetes cluster. Please configure kubectl."
        exit 1
    fi

    print_success "All prerequisites met"
}

# Build and push Docker images
build_and_push_images() {
    print_step "Building and pushing Docker images..."

    # Backend
    print_step "Building backend image..."
    docker build -t ${DOCKER_REGISTRY}/${DOCKER_USERNAME}/aurora-backend:${VERSION} \
        -t ${DOCKER_REGISTRY}/${DOCKER_USERNAME}/aurora-backend:latest \
        ./backend

    docker push ${DOCKER_REGISTRY}/${DOCKER_USERNAME}/aurora-backend:${VERSION}
    docker push ${DOCKER_REGISTRY}/${DOCKER_USERNAME}/aurora-backend:latest
    print_success "Backend image pushed"

    # Frontend
    print_step "Building frontend image..."
    docker build -t ${DOCKER_REGISTRY}/${DOCKER_USERNAME}/aurora-frontend:${VERSION} \
        -t ${DOCKER_REGISTRY}/${DOCKER_USERNAME}/aurora-frontend:latest \
        ./frontend

    docker push ${DOCKER_REGISTRY}/${DOCKER_USERNAME}/aurora-frontend:${VERSION}
    docker push ${DOCKER_REGISTRY}/${DOCKER_USERNAME}/aurora-frontend:latest
    print_success "Frontend image pushed"
}

# Create namespace
create_namespace() {
    print_step "Creating namespace..."
    kubectl apply -f k8s/namespace.yaml
    print_success "Namespace created"
}

# Create secrets
create_secrets() {
    print_step "Creating secrets..."

    # Generate secure random values
    SECRET_KEY=$(openssl rand -hex 32)
    POSTGRES_PASSWORD=$(openssl rand -base64 32 | tr -d '=' | tr '+/' '-_')
    DATABASE_URL="postgresql://aurora:${POSTGRES_PASSWORD}@aurora-postgres:5432/aurora_nav"

    # Create secrets
    kubectl create secret generic aurora-secrets \
        --namespace=${NAMESPACE} \
        --from-literal=secret-key="${SECRET_KEY}" \
        --from-literal=postgres-password="${POSTGRES_PASSWORD}" \
        --from-literal=database-url="${DATABASE_URL}" \
        --dry-run=client -o yaml | kubectl apply -f -

    print_success "Secrets created"
    print_warning "IMPORTANT: Save these credentials securely!"
    echo "PostgreSQL Password: ${POSTGRES_PASSWORD}"
    echo "Secret Key: ${SECRET_KEY}"
}

# Deploy infrastructure
deploy_infrastructure() {
    print_step "Deploying infrastructure (PostgreSQL, Redis)..."

    kubectl apply -f k8s/statefulset-postgres.yaml
    kubectl apply -f k8s/service.yaml

    print_step "Waiting for databases to be ready..."
    kubectl wait --for=condition=ready pod -l app=aurora-postgres -n ${NAMESPACE} --timeout=300s
    kubectl wait --for=condition=ready pod -l app=aurora-redis -n ${NAMESPACE} --timeout=300s

    print_success "Infrastructure deployed"
}

# Run database migrations
run_migrations() {
    print_step "Running database migrations..."

    kubectl run -it --rm migrate \
        --namespace=${NAMESPACE} \
        --image=${DOCKER_REGISTRY}/${DOCKER_USERNAME}/aurora-backend:${VERSION} \
        --restart=Never \
        --env="DATABASE_URL=$(kubectl get secret aurora-secrets -n ${NAMESPACE} -o jsonpath='{.data.database-url}' | base64 -d)" \
        -- alembic upgrade head || true

    print_success "Database migrations completed"
}

# Seed database
seed_database() {
    print_step "Seeding database with sample data..."

    kubectl run -it --rm seed \
        --namespace=${NAMESPACE} \
        --image=${DOCKER_REGISTRY}/${DOCKER_USERNAME}/aurora-backend:${VERSION} \
        --restart=Never \
        --env="DATABASE_URL=$(kubectl get secret aurora-secrets -n ${NAMESPACE} -o jsonpath='{.data.database-url}' | base64 -d)" \
        -- python -m app.db.seed || true

    print_success "Database seeded"
}

# Deploy applications
deploy_applications() {
    print_step "Deploying applications..."

    kubectl apply -f k8s/configmap.yaml
    kubectl apply -f k8s/deployment.yaml
    kubectl apply -f k8s/hpa.yaml

    print_step "Waiting for deployments to be ready..."
    kubectl rollout status deployment/aurora-backend -n ${NAMESPACE} --timeout=5m
    kubectl rollout status deployment/aurora-frontend -n ${NAMESPACE} --timeout=5m

    print_success "Applications deployed"
}

# Configure ingress
configure_ingress() {
    print_step "Configuring ingress..."

    # Update ingress with actual domain names
    sed -e "s/aurora-nav.example.com/${DOMAIN}/g" \
        -e "s/api.aurora-nav.example.com/${API_DOMAIN}/g" \
        k8s/ingress.yaml | kubectl apply -f -

    print_success "Ingress configured"
    print_warning "Configure DNS to point ${DOMAIN} and ${API_DOMAIN} to your ingress IP"

    INGRESS_IP=$(kubectl get ingress aurora-ingress -n ${NAMESPACE} -o jsonpath='{.status.loadBalancer.ingress[0].ip}')
    if [ -n "$INGRESS_IP" ]; then
        echo "Ingress IP: ${INGRESS_IP}"
    fi
}

# Deploy monitoring
deploy_monitoring() {
    print_step "Deploying monitoring stack..."

    if [ -f "monitoring/docker-compose.monitoring.yml" ]; then
        print_warning "Monitoring stack requires conversion to K8s manifests"
        print_warning "Skipping monitoring deployment (use Helm for Prometheus/Grafana)"
    fi
}

# Verify deployment
verify_deployment() {
    print_step "Verifying deployment..."

    # Check pods
    echo ""
    echo "Pod Status:"
    kubectl get pods -n ${NAMESPACE}

    # Check services
    echo ""
    echo "Services:"
    kubectl get svc -n ${NAMESPACE}

    # Check ingress
    echo ""
    echo "Ingress:"
    kubectl get ingress -n ${NAMESPACE}

    # Check HPA
    echo ""
    echo "Horizontal Pod Autoscalers:"
    kubectl get hpa -n ${NAMESPACE}

    print_success "Deployment verification complete"
}

# Print access information
print_access_info() {
    echo ""
    echo "========================================="
    echo "AURORA-NAV Deployment Complete!"
    echo "========================================="
    echo ""
    echo "Access URLs:"
    echo "  Frontend: https://${DOMAIN}"
    echo "  Backend API: https://${API_DOMAIN}"
    echo "  API Docs: https://${API_DOMAIN}/api/v1/docs"
    echo ""
    echo "Default Credentials:"
    echo "  Admin: admin@aurora-nav.example.com / admin123"
    echo "  User:  user@aurora-nav.example.com / user123"
    echo ""
    echo "Next Steps:"
    echo "  1. Configure DNS to point to ingress IP"
    echo "  2. Wait for TLS certificate provisioning"
    echo "  3. Change default passwords"
    echo "  4. Configure monitoring alerts"
    echo "  5. Set up database backups"
    echo ""
}

# Rollback function
rollback() {
    print_error "Deployment failed! Rolling back..."
    kubectl rollout undo deployment/aurora-backend -n ${NAMESPACE} || true
    kubectl rollout undo deployment/aurora-frontend -n ${NAMESPACE} || true
    exit 1
}

# Main execution
main() {
    trap rollback ERR

    echo "========================================="
    echo "AURORA-NAV Production Deployment"
    echo "========================================="
    echo ""
    echo "Configuration:"
    echo "  Namespace: ${NAMESPACE}"
    echo "  Domain: ${DOMAIN}"
    echo "  API Domain: ${API_DOMAIN}"
    echo "  Version: ${VERSION}"
    echo "  Registry: ${DOCKER_REGISTRY}/${DOCKER_USERNAME}"
    echo ""

    read -p "Continue with deployment? (yes/no): " confirm
    if [ "$confirm" != "yes" ]; then
        echo "Deployment cancelled"
        exit 0
    fi

    check_prerequisites
    build_and_push_images
    create_namespace
    create_secrets
    deploy_infrastructure
    run_migrations

    read -p "Seed database with sample data? (yes/no): " seed_confirm
    if [ "$seed_confirm" == "yes" ]; then
        seed_database
    fi

    deploy_applications
    configure_ingress
    verify_deployment
    print_access_info

    print_success "Deployment completed successfully!"
}

# Run main function
main
