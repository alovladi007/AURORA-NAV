#!/bin/bash
# Database Backup Script for AURORA-NAV
# Supports both local Docker and Kubernetes deployments

set -e

# Configuration
NAMESPACE="${NAMESPACE:-aurora-nav}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
S3_BUCKET="${S3_BUCKET:-}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="aurora_nav_backup_${TIMESTAMP}.sql"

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

print_info() {
    echo -e "${YELLOW}ℹ${NC} $1"
}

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

# Backup from Kubernetes
backup_kubernetes() {
    print_info "Backing up from Kubernetes cluster..."

    POD_NAME=$(kubectl get pod -n ${NAMESPACE} -l app=aurora-postgres -o jsonpath='{.items[0].metadata.name}')

    if [ -z "$POD_NAME" ]; then
        print_error "PostgreSQL pod not found"
        exit 1
    fi

    print_info "Using pod: ${POD_NAME}"

    # Create backup directory
    mkdir -p ${BACKUP_DIR}

    # Perform backup
    kubectl exec -n ${NAMESPACE} ${POD_NAME} -- \
        pg_dump -U aurora -d aurora_nav --clean --if-exists \
        > ${BACKUP_DIR}/${BACKUP_FILE}

    print_success "Backup created: ${BACKUP_DIR}/${BACKUP_FILE}"
}

# Backup from Docker
backup_docker() {
    print_info "Backing up from Docker container..."

    CONTAINER_ID=$(docker ps | grep aurora-postgres | awk '{print $1}')

    if [ -z "$CONTAINER_ID" ]; then
        print_error "PostgreSQL container not found"
        exit 1
    fi

    print_info "Using container: ${CONTAINER_ID}"

    # Create backup directory
    mkdir -p ${BACKUP_DIR}

    # Perform backup
    docker exec ${CONTAINER_ID} \
        pg_dump -U aurora -d aurora_nav --clean --if-exists \
        > ${BACKUP_DIR}/${BACKUP_FILE}

    print_success "Backup created: ${BACKUP_DIR}/${BACKUP_FILE}"
}

# Compress backup
compress_backup() {
    print_info "Compressing backup..."

    gzip ${BACKUP_DIR}/${BACKUP_FILE}
    BACKUP_FILE="${BACKUP_FILE}.gz"

    BACKUP_SIZE=$(du -h ${BACKUP_DIR}/${BACKUP_FILE} | cut -f1)
    print_success "Backup compressed: ${BACKUP_DIR}/${BACKUP_FILE} (${BACKUP_SIZE})"
}

# Upload to S3
upload_to_s3() {
    if [ -n "$S3_BUCKET" ]; then
        print_info "Uploading to S3..."

        if command -v aws &> /dev/null; then
            aws s3 cp ${BACKUP_DIR}/${BACKUP_FILE} s3://${S3_BUCKET}/backups/${BACKUP_FILE}
            print_success "Uploaded to S3: s3://${S3_BUCKET}/backups/${BACKUP_FILE}"
        else
            print_error "AWS CLI not found. Skipping S3 upload."
        fi
    fi
}

# Clean old backups
clean_old_backups() {
    print_info "Cleaning backups older than ${RETENTION_DAYS} days..."

    find ${BACKUP_DIR} -name "aurora_nav_backup_*.sql.gz" -mtime +${RETENTION_DAYS} -delete

    REMAINING=$(find ${BACKUP_DIR} -name "aurora_nav_backup_*.sql.gz" | wc -l)
    print_success "Cleanup complete. ${REMAINING} backups retained."
}

# Verify backup
verify_backup() {
    print_info "Verifying backup integrity..."

    if gunzip -t ${BACKUP_DIR}/${BACKUP_FILE} 2>/dev/null; then
        print_success "Backup integrity verified"
    else
        print_error "Backup verification failed!"
        exit 1
    fi
}

# Main execution
main() {
    echo "========================================="
    echo "AURORA-NAV Database Backup"
    echo "========================================="
    echo ""

    ENV=$(detect_environment)
    print_info "Detected environment: ${ENV}"

    case $ENV in
        kubernetes)
            backup_kubernetes
            ;;
        docker)
            backup_docker
            ;;
        *)
            print_error "Could not detect environment. Make sure PostgreSQL is running."
            exit 1
            ;;
    esac

    compress_backup
    verify_backup
    upload_to_s3
    clean_old_backups

    echo ""
    print_success "Backup completed successfully!"
    echo "Backup file: ${BACKUP_DIR}/${BACKUP_FILE}"
}

# Run main function
main
