#!/bin/bash
# Configure Kong Gateway for AURORA-NAV
# Creates services, routes, and plugins via Kong Admin API

set -e

KONG_ADMIN_URL="${KONG_ADMIN_URL:-http://localhost:8001}"

echo "========================================="
echo "Kong Gateway Configuration"
echo "========================================="
echo ""

# Wait for Kong to be ready
echo "Waiting for Kong to be ready..."
until curl -s $KONG_ADMIN_URL/status | grep -q "database"; do
    sleep 2
    echo "  Still waiting..."
done
echo "✓ Kong is ready"
echo ""

# Create Auth Service
echo "Creating Auth Service..."
curl -i -X POST $KONG_ADMIN_URL/services \
    --data name=auth-service \
    --data url='http://auth-service:8001' \
    --data retries=3 \
    --data connect_timeout=60000 \
    --data write_timeout=60000 \
    --data read_timeout=60000

# Create Auth Routes
echo "Creating Auth routes..."
curl -i -X POST $KONG_ADMIN_URL/services/auth-service/routes \
    --data 'paths[]=/api/v1/auth' \
    --data 'name=auth-routes'

curl -i -X POST $KONG_ADMIN_URL/services/auth-service/routes \
    --data 'paths[]=/api/v1/users' \
    --data 'name=users-routes'

# Create Navigation Service
echo "Creating Navigation Service..."
curl -i -X POST $KONG_ADMIN_URL/services \
    --data name=navigation-service \
    --data url='http://navigation-service:8002' \
    --data retries=2

curl -i -X POST $KONG_ADMIN_URL/services/navigation-service/routes \
    --data 'paths[]=/api/v1/navigation' \
    --data 'name=navigation-routes'

# Create Simulation Service
echo "Creating Simulation Service..."
curl -i -X POST $KONG_ADMIN_URL/services \
    --data name=simulation-service \
    --data url='http://simulation-service:8003' \
    --data retries=1 \
    --data write_timeout=300000 \
    --data read_timeout=300000

curl -i -X POST $KONG_ADMIN_URL/services/simulation-service/routes \
    --data 'paths[]=/api/v1/missions' \
    --data 'name=missions-routes'

curl -i -X POST $KONG_ADMIN_URL/services/simulation-service/routes \
    --data 'paths[]=/api/v1/simulations' \
    --data 'name=simulations-routes'

# Create Analytics Service
echo "Creating Analytics Service..."
curl -i -X POST $KONG_ADMIN_URL/services \
    --data name=analytics-service \
    --data url='http://analytics-service:8004' \
    --data retries=3

curl -i -X POST $KONG_ADMIN_URL/services/analytics-service/routes \
    --data 'paths[]=/api/v1/metrics' \
    --data 'name=metrics-routes'

curl -i -X POST $KONG_ADMIN_URL/services/analytics-service/routes \
    --data 'paths[]=/api/v1/dashboard' \
    --data 'name=dashboard-routes'

# Enable CORS globally
echo "Enabling CORS plugin..."
curl -i -X POST $KONG_ADMIN_URL/plugins \
    --data name=cors \
    --data 'config.origins=*' \
    --data 'config.methods=GET' \
    --data 'config.methods=POST' \
    --data 'config.methods=PUT' \
    --data 'config.methods=DELETE' \
    --data 'config.methods=OPTIONS' \
    --data 'config.credentials=true' \
    --data 'config.max_age=3600'

# Enable Prometheus plugin
echo "Enabling Prometheus metrics..."
curl -i -X POST $KONG_ADMIN_URL/plugins \
    --data name=prometheus \
    --data 'config.per_consumer=true' \
    --data 'config.status_code_metrics=true' \
    --data 'config.latency_metrics=true'

# Enable global rate limiting
echo "Enabling rate limiting..."
curl -i -X POST $KONG_ADMIN_URL/plugins \
    --data name=rate-limiting \
    --data 'config.minute=1000' \
    --data 'config.hour=50000' \
    --data 'config.policy=redis' \
    --data 'config.redis_host=redis' \
    --data 'config.redis_port=6379'

# Enable request/response logging
echo "Enabling request logging..."
curl -i -X POST $KONG_ADMIN_URL/plugins \
    --data name=file-log \
    --data 'config.path=/tmp/kong-requests.log'

echo ""
echo "✓ Kong configuration complete!"
echo ""
echo "Access points:"
echo "  - Kong Proxy (HTTP): http://localhost:8000"
echo "  - Kong Admin API: http://localhost:8001"
echo "  - Kong Manager UI: http://localhost:8002"
echo "  - Konga Admin UI: http://localhost:1337"
echo ""
echo "Test API:"
echo "  curl http://localhost:8000/api/v1/auth/health"
echo ""
