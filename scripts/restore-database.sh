#!/bin/bash
# Database Restore Script for AURORA-NAV
# Supports both local Docker and Kubernetes deployments

set -e

# Configuration
NAMESPACE="${NAMESPACE:-aurora-nav}"
BACKUP_FILE="${1:-}"

# Colors
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

print_success() {
    echo -e "${GREEN}✓${NC} $1"
}

print_error() {
    echo -e "${RED}✗${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}⚠${NC} $1"
}

print_info() {
    echo -e "${YELLOW}ℹ${NC} $1"
}

# Check if backup file is provided
if [ -z "$BACKUP_FILE" ]; then
    print_error "Usage: $0 <backup_file>"
    echo ""
    echo "Available backups:"
    ls -lh ./backups/*.sql.gz 2>/dev/null || echo "  No backups found in ./backups/"
    exit 1
fi

# Check if backup file exists
if [ ! -f "$BACKUP_FILE" ]; then
    print_error "Backup file not found: $BACKUP_FILE"
    exit 1
fi

# Detect environment
detect_environment() {
    if kubectl get namespace ${NAMESPACE} &> /dev/null; then
        echo "kubernetes"
    elif docker ps | grep -q aurora-postgres; then
        echo "docker"
    else
        echo "unknown"
    fi
}

# Decompress backup if needed
prepare_backup() {
    if [[ "$BACKUP_FILE" == *.gz ]]; then
        print_info "Decompressing backup..."
        TEMP_FILE="/tmp/aurora_restore_$(date +%s).sql"
        gunzip -c "$BACKUP_FILE" > "$TEMP_FILE"
        RESTORE_FILE="$TEMP_FILE"
    else
        RESTORE_FILE="$BACKUP_FILE"
    fi

    print_success "Backup prepared: $RESTORE_FILE"
}

# Restore to Kubernetes
restore_kubernetes() {
    print_info "Restoring to Kubernetes cluster..."

    POD_NAME=$(kubectl get pod -n ${NAMESPACE} -l app=aurora-postgres -o jsonpath='{.items[0].metadata.name}')

    if [ -z "$POD_NAME" ]; then
        print_error "PostgreSQL pod not found"
        exit 1
    fi

    print_warning "This will OVERWRITE the existing database!"
    read -p "Continue with restore? (yes/no): " confirm
    if [ "$confirm" != "yes" ]; then
        print_info "Restore cancelled"
        exit 0
    fi

    # Copy backup to pod
    print_info "Copying backup to pod..."
    kubectl cp "$RESTORE_FILE" ${NAMESPACE}/${POD_NAME}:/tmp/restore.sql

    # Restore database
    print_info "Restoring database..."
    kubectl exec -n ${NAMESPACE} ${POD_NAME} -- \
        psql -U aurora -d aurora_nav -f /tmp/restore.sql

    # Clean up
    kubectl exec -n ${NAMESPACE} ${POD_NAME} -- rm /tmp/restore.sql

    print_success "Database restored successfully"
}

# Restore to Docker
restore_docker() {
    print_info "Restoring to Docker container..."

    CONTAINER_ID=$(docker ps | grep aurora-postgres | awk '{print $1}')

    if [ -z "$CONTAINER_ID" ]; then
        print_error "PostgreSQL container not found"
        exit 1
    fi

    print_warning "This will OVERWRITE the existing database!"
    read -p "Continue with restore? (yes/no): " confirm
    if [ "$confirm" != "yes" ]; then
        print_info "Restore cancelled"
        exit 0
    fi

    # Copy backup to container
    print_info "Copying backup to container..."
    docker cp "$RESTORE_FILE" ${CONTAINER_ID}:/tmp/restore.sql

    # Restore database
    print_info "Restoring database..."
    docker exec ${CONTAINER_ID} \
        psql -U aurora -d aurora_nav -f /tmp/restore.sql

    # Clean up
    docker exec ${CONTAINER_ID} rm /tmp/restore.sql

    print_success "Database restored successfully"
}

# Cleanup
cleanup() {
    if [ -n "$TEMP_FILE" ] && [ -f "$TEMP_FILE" ]; then
        rm "$TEMP_FILE"
    fi
}

# Main execution
main() {
    trap cleanup EXIT

    echo "========================================="
    echo "AURORA-NAV Database Restore"
    echo "========================================="
    echo ""
    echo "Backup file: $BACKUP_FILE"
    echo ""

    ENV=$(detect_environment)
    print_info "Detected environment: ${ENV}"

    prepare_backup

    case $ENV in
        kubernetes)
            restore_kubernetes
            ;;
        docker)
            restore_docker
            ;;
        *)
            print_error "Could not detect environment. Make sure PostgreSQL is running."
            exit 1
            ;;
    esac

    print_success "Restore completed successfully!"
}

# Run main function
main
