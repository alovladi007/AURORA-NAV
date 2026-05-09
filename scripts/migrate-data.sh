#!/bin/bash
# Data Migration Script
# Migrates data from monolith database to microservices databases

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAMESPACE="${NAMESPACE:-aurora-nav}"

echo "========================================="
echo "AURORA-NAV Data Migration"
echo "========================================="
echo ""

# Color codes
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

log_info() {
    echo -e "${GREEN}✓${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}⚠${NC} $1"
}

log_error() {
    echo -e "${RED}✗${NC} $1"
}

# Get database pod
get_db_pod() {
    local db_label=$1
    kubectl get pod -n ${NAMESPACE} -l app=${db_label} -o jsonpath="{.items[0].metadata.name}"
}

# Execute SQL on a database
exec_sql() {
    local pod=$1
    local database=$2
    local sql=$3

    kubectl exec -n ${NAMESPACE} ${pod} -- psql -U aurora -d ${database} -c "${sql}"
}

# Migrate users to auth-service
migrate_users() {
    echo ""
    log_info "Migrating users to auth-service..."

    local main_pod=$(get_db_pod "postgresql")
    local auth_pod=$(get_db_pod "auth-db")

    # Export users from main database
    log_info "Exporting users..."
    kubectl exec -n ${NAMESPACE} ${main_pod} -- psql -U aurora -d aurora_nav -c \
        "COPY (SELECT id, username, email, hashed_password, created_at, updated_at FROM users) TO STDOUT WITH CSV HEADER" > /tmp/users.csv

    # Import to auth database
    log_info "Importing to auth-service database..."
    kubectl cp /tmp/users.csv ${NAMESPACE}/${auth_pod}:/tmp/users.csv

    kubectl exec -n ${NAMESPACE} ${auth_pod} -- psql -U aurora -d auth_db <<EOF
-- Create users table if not exists
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(255) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    is_active BOOLEAN DEFAULT true,
    is_superuser BOOLEAN DEFAULT false,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Import data
\copy users (id, username, email, hashed_password, created_at, updated_at) FROM '/tmp/users.csv' CSV HEADER;

-- Update sequence
SELECT setval('users_id_seq', (SELECT MAX(id) FROM users));
EOF

    rm /tmp/users.csv
    log_info "Users migrated: $(exec_sql ${auth_pod} auth_db 'SELECT COUNT(*) FROM users;' | grep -oP '\d+' | head -1)"
}

# Migrate missions to simulation-service
migrate_missions() {
    echo ""
    log_info "Migrating missions to simulation-service..."

    local main_pod=$(get_db_pod "postgresql")
    local sim_pod=$(get_db_pod "simulation-db")

    # Export missions
    log_info "Exporting missions..."
    kubectl exec -n ${NAMESPACE} ${main_pod} -- psql -U aurora -d aurora_nav -c \
        "COPY (SELECT id, user_id, name, description, status, created_at, updated_at FROM missions) TO STDOUT WITH CSV HEADER" > /tmp/missions.csv

    # Import to simulation database
    log_info "Importing to simulation-service database..."
    kubectl cp /tmp/missions.csv ${NAMESPACE}/${sim_pod}:/tmp/missions.csv

    kubectl exec -n ${NAMESPACE} ${sim_pod} -- psql -U aurora -d simulation_db <<EOF
-- Create missions table if not exists
CREATE TABLE IF NOT EXISTS missions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    status VARCHAR(50) DEFAULT 'pending',
    config JSONB DEFAULT '{}',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP
);

-- Import data
\copy missions (id, user_id, name, description, status, created_at, updated_at) FROM '/tmp/missions.csv' CSV HEADER;

-- Update sequence
SELECT setval('missions_id_seq', (SELECT MAX(id) FROM missions));
EOF

    rm /tmp/missions.csv
    log_info "Missions migrated: $(exec_sql ${sim_pod} simulation_db 'SELECT COUNT(*) FROM missions;' | grep -oP '\d+' | head -1)"
}

# Migrate navigation data to TimescaleDB
migrate_navigation_data() {
    echo ""
    log_info "Migrating navigation data to TimescaleDB..."

    local main_pod=$(get_db_pod "postgresql")
    local timescale_pod=$(get_db_pod "timescaledb")

    # Check if source table exists
    if ! kubectl exec -n ${NAMESPACE} ${main_pod} -- psql -U aurora -d aurora_nav -c "\dt navigation_solutions" | grep -q "navigation_solutions"; then
        log_warn "No navigation_solutions table in main database, skipping..."
        return
    fi

    # Export navigation solutions
    log_info "Exporting navigation solutions..."
    kubectl exec -n ${NAMESPACE} ${main_pod} -- psql -U aurora -d aurora_nav -c \
        "COPY navigation_solutions TO STDOUT WITH CSV HEADER" > /tmp/nav_solutions.csv

    # Import to TimescaleDB
    log_info "Importing to TimescaleDB..."
    kubectl cp /tmp/nav_solutions.csv ${NAMESPACE}/${timescale_pod}:/tmp/nav_solutions.csv

    kubectl exec -n ${NAMESPACE} ${timescale_pod} -- psql -U aurora -d sensor_data -c \
        "\copy navigation_solutions FROM '/tmp/nav_solutions.csv' CSV HEADER;"

    rm /tmp/nav_solutions.csv
    log_info "Navigation solutions migrated"
}

# Migrate analytics data
migrate_analytics() {
    echo ""
    log_info "Migrating analytics to analytics-service..."

    local main_pod=$(get_db_pod "postgresql")
    local analytics_pod=$(get_db_pod "analytics-db")

    # Create aggregated metrics in analytics database
    kubectl exec -n ${NAMESPACE} ${analytics_pod} -- psql -U aurora -d analytics_db <<EOF
-- Create metrics table
CREATE TABLE IF NOT EXISTS daily_metrics (
    id SERIAL PRIMARY KEY,
    date DATE NOT NULL,
    metric_name VARCHAR(255) NOT NULL,
    metric_value NUMERIC,
    dimensions JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(date, metric_name, dimensions)
);

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_daily_metrics_date ON daily_metrics(date DESC);
CREATE INDEX IF NOT EXISTS idx_daily_metrics_name ON daily_metrics(metric_name);
EOF

    log_info "Analytics schema created"
}

# Verify migration
verify_migration() {
    echo ""
    log_info "Verifying migration..."

    local auth_pod=$(get_db_pod "auth-db")
    local sim_pod=$(get_db_pod "simulation-db")
    local timescale_pod=$(get_db_pod "timescaledb")

    echo ""
    echo "Migration Summary:"
    echo "  Users: $(exec_sql ${auth_pod} auth_db 'SELECT COUNT(*) FROM users;' | grep -oP '\d+' | head -1)"
    echo "  Missions: $(exec_sql ${sim_pod} simulation_db 'SELECT COUNT(*) FROM missions;' | grep -oP '\d+' | head -1)"

    if kubectl exec -n ${NAMESPACE} ${timescale_pod} -- psql -U aurora -d sensor_data -c "\dt navigation_solutions" | grep -q "navigation_solutions"; then
        echo "  Navigation Solutions: $(exec_sql ${timescale_pod} sensor_data 'SELECT COUNT(*) FROM navigation_solutions;' | grep -oP '\d+' | head -1)"
    fi

    log_info "Verification complete"
}

# Rollback migration (if needed)
rollback() {
    log_warn "Rolling back migration..."

    local auth_pod=$(get_db_pod "auth-db")
    local sim_pod=$(get_db_pod "simulation-db")
    local analytics_pod=$(get_db_pod "analytics-db")

    # Truncate tables
    exec_sql ${auth_pod} auth_db "TRUNCATE users CASCADE;"
    exec_sql ${sim_pod} simulation_db "TRUNCATE missions CASCADE;"
    exec_sql ${analytics_pod} analytics_db "TRUNCATE daily_metrics CASCADE;"

    log_info "Rollback complete"
}

# Main execution
main() {
    echo "This will migrate data from the monolith to microservices databases."
    echo ""
    read -p "Continue? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        log_warn "Migration cancelled"
        exit 0
    fi

    migrate_users
    migrate_missions
    migrate_navigation_data
    migrate_analytics
    verify_migration

    echo ""
    echo "========================================="
    echo "Migration Complete! ✓"
    echo "========================================="
    echo ""
    echo "The monolith database is still intact."
    echo "To rollback, run: $0 --rollback"
    echo ""
}

# Parse arguments
if [[ "$1" == "--rollback" ]]; then
    rollback
elif [[ "$1" == "--verify" ]]; then
    verify_migration
elif [[ "$1" == "--help" ]]; then
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  --rollback    Rollback the migration"
    echo "  --verify      Verify migration status"
    echo "  --help        Show this help message"
else
    main
fi
