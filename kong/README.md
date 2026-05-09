## Kong API Gateway for AURORA-NAV

Centralized API management, rate limiting, authentication, and monitoring.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  Kong API Gateway                       │
│  (Centralized entry point for all API traffic)         │
└───────────┬────────────┬────────────┬───────────────────┘
            │            │            │
    ┌───────▼──┐   ┌─────▼────┐  ┌───▼──────┐  ┌─────────┐
    │  Auth    │   │ Nav Svc  │  │   Sim    │  │ Analytics│
    │ Service  │   │          │  │ Service  │  │ Service  │
    └──────────┘   └──────────┘  └──────────┘  └─────────┘
```

## Features

### ✅ Unified API Gateway
- Single entry point for all microservices
- Path-based routing
- Service discovery
- Load balancing

### ✅ Rate Limiting
- Tier-based limits (Free: 100/min, Pro: 1000/min)
- Redis-backed distributed rate limiting
- Per-consumer and global limits
- Graceful degradation

### ✅ Authentication & Authorization
- JWT authentication
- API key management
- ACL (Access Control Lists)
- Consumer groups

### ✅ Traffic Management
- Request/response transformation
- Header manipulation
- CORS handling
- Circuit breaking

### ✅ Observability
- Prometheus metrics export
- Request logging
- Latency tracking
- Error rate monitoring

## Installation

### Start Kong

```bash
# Start Kong with PostgreSQL
docker-compose -f kong/docker-compose.kong.yml up -d

# Wait for Kong to be ready
docker-compose -f kong/docker-compose.kong.yml logs -f kong

# Configure Kong
./kong/scripts/configure-kong.sh
```

### Access Points

- **Kong Proxy (HTTP)**: http://localhost:8000
- **Kong Admin API**: http://localhost:8001
- **Kong Manager UI**: http://localhost:8002
- **Konga Admin UI**: http://localhost:1337

## Configuration

### Services

Each microservice is registered as a Kong service:

```bash
# Auth Service
curl http://localhost:8001/services/auth-service

# Navigation Service
curl http://localhost:8001/services/navigation-service

# Simulation Service
curl http://localhost:8001/services/simulation-service

# Analytics Service
curl http://localhost:8001/services/analytics-service
```

### Routes

API routes mapped to services:

| Route | Service | Methods | Timeout |
|-------|---------|---------|---------|
| `/api/v1/auth/*` | auth-service | POST, GET | 60s |
| `/api/v1/navigation/*` | navigation-service | POST, GET | 120s |
| `/api/v1/missions/*` | simulation-service | POST, GET | 300s |
| `/api/v1/metrics/*` | analytics-service | POST, GET | 60s |

### Plugins

#### Global Plugins

**CORS**
```yaml
config:
  origins: ["*"]
  methods: [GET, POST, PUT, DELETE, OPTIONS]
  credentials: true
  max_age: 3600
```

**Rate Limiting** (Global)
```yaml
config:
  minute: 1000
  hour: 50000
  policy: redis
```

**Prometheus**
```yaml
config:
  per_consumer: true
  status_code_metrics: true
  latency_metrics: true
```

#### Route-Specific Plugins

**Navigation Service** (Higher limits for Pro users)
```yaml
config:
  minute: 1000  # Pro tier
  hour: 50000
```

**Simulation Service** (Lower limits, compute-intensive)
```yaml
config:
  minute: 10
  hour: 100
```

## Usage Examples

### Via Kong Gateway (Recommended)

```bash
# Auth - User signup
curl -X POST http://localhost:8000/api/v1/auth/signup \
  -H "Content-Type: application/json" \
  -d '{
    "email": "user@example.com",
    "password": "password123",
    "full_name": "Test User",
    "organization_id": 1
  }'

# Navigation - Compute solution
curl -X POST http://localhost:8000/api/v1/navigation/solution \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{
    "mission_id": 1,
    "imu_data": {...},
    "dvl_data": {...},
    "depth_data": 100.0
  }'

# Simulation - Create mission
curl -X POST http://localhost:8000/api/v1/missions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{
    "name": "Survey Mission",
    "mission_type": "survey",
    "project_id": 1,
    "start_location": [37.7749, -122.4194, 0],
    "waypoints": [...]
  }'

# Analytics - Get dashboard
curl http://localhost:8000/api/v1/dashboard?time_range_hours=24 \
  -H "Authorization: Bearer <token>"
```

### Direct to Service (Not Recommended)

```bash
# Bypasses Kong - no rate limiting, auth, logging
curl http://localhost:8001/api/v1/auth/health  # Auth service
curl http://localhost:8002/health               # Navigation service
```

## Rate Limiting

### Tiers

| Tier | Requests/Min | Requests/Hour | Use Case |
|------|--------------|---------------|----------|
| Free | 100 | 5,000 | Testing, development |
| Pro | 1,000 | 50,000 | Production apps |
| Simulation | 10 | 100 | Compute-intensive (special limit) |

### Headers

Kong adds rate limit headers to responses:

```
X-RateLimit-Limit-Minute: 1000
X-RateLimit-Remaining-Minute: 995
X-RateLimit-Reset: 1234567890
```

### Exceeded

When rate limit is exceeded:

```json
{
  "message": "API rate limit exceeded"
}
```

Status code: `429 Too Many Requests`

## Authentication

### JWT

```bash
# Generate JWT secret for consumer
curl -X POST http://localhost:8001/consumers/admin-user/jwt \
  --data "key=admin-jwt-key" \
  --data "algorithm=HS256" \
  --data "secret=your-secret-key"

# Use JWT in requests
curl http://localhost:8000/api/v1/navigation/solution \
  -H "Authorization: Bearer <jwt-token>"
```

### API Key (Alternative)

```bash
# Create API key
curl -X POST http://localhost:8001/consumers/admin-user/key-auth \
  --data "key=my-api-key"

# Use API key
curl http://localhost:8000/api/v1/metrics \
  -H "apikey: my-api-key"
```

## Monitoring

### Prometheus Metrics

Kong exposes metrics at `http://localhost:8001/metrics`:

```
kong_http_requests_total
kong_latency_bucket
kong_bandwidth_bytes
kong_upstream_status
kong_datastore_reachable
```

### Grafana Dashboard

Import Kong dashboard:

```bash
# Access Prometheus
curl http://localhost:9091/api/v1/query?query=kong_http_requests_total

# View in Grafana (import dashboard ID: 7424)
```

## Health Checks

Kong performs active health checks:

```yaml
healthchecks:
  active:
    healthy:
      interval: 10  # Check every 10s
      successes: 2  # Mark healthy after 2 successes
    unhealthy:
      http_failures: 3  # Mark unhealthy after 3 failures
    http_path: /health
  passive:
    healthy:
      successes: 3
    unhealthy:
      http_failures: 5
```

Unhealthy upstreams are automatically removed from load balancer.

## Traffic Splitting (Canary)

```bash
# Create upstream with targets
curl -X POST http://localhost:8001/upstreams \
  --data name=auth-upstream

# Add v1 target (90% traffic)
curl -X POST http://localhost:8001/upstreams/auth-upstream/targets \
  --data target='auth-service-v1:8001' \
  --data weight=90

# Add canary target (10% traffic)
curl -X POST http://localhost:8001/upstreams/auth-upstream/targets \
  --data target='auth-service-canary:8001' \
  --data weight=10
```

## Troubleshooting

### Check Kong Status

```bash
curl http://localhost:8001/status
```

### View Services

```bash
curl http://localhost:8001/services
```

### View Routes

```bash
curl http://localhost:8001/routes
```

### View Plugins

```bash
curl http://localhost:8001/plugins
```

### Logs

```bash
docker-compose -f kong/docker-compose.kong.yml logs -f kong
```

## Next Steps

- **Session 5**: TimescaleDB for time-series sensor data
- **Session 6**: MinIO Data Lake with Apache Iceberg
- **Session 7**: Apache Flink for stream processing
