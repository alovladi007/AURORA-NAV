# AURORA-NAV Microservices Architecture

This directory contains the microservices implementation of AURORA-NAV.

## Services

### 1. Auth Service (Port 8001)
- User authentication and authorization
- Organization management
- JWT token generation
- User CRUD operations

**Endpoints:**
- POST `/api/v1/auth/signup` - Create new user
- POST `/api/v1/auth/login` - User login
- GET `/api/v1/users/me` - Get current user
- POST `/api/v1/organizations` - Create organization

### 2. Navigation Service (Port 8002)
- Navigation solution computation
- INS drift detection
- DVL aiding integration
- Acoustic positioning

**Endpoints:**
- POST `/api/v1/navigation/solution` - Compute navigation solution
- POST `/api/v1/navigation/ins-drift` - Check INS drift
- POST `/api/v1/navigation/dvl-aiding` - Apply DVL aiding
- POST `/api/v1/navigation/acoustic-fix` - Compute acoustic fix
- GET `/api/v1/navigation/solutions/{mission_id}` - Get mission solutions

### 3. Simulation Service (Port 8003)
- Mission simulation
- Scenario execution
- Trajectory generation
- Sensor data simulation

**Endpoints:**
- POST `/api/v1/missions` - Create mission
- GET `/api/v1/missions/{id}` - Get mission
- POST `/api/v1/simulations` - Start simulation
- GET `/api/v1/simulations/{id}` - Get simulation status
- GET `/api/v1/simulations/{id}/results` - Get simulation results

### 4. Analytics Service (Port 8004)
- Metrics collection
- Dashboard aggregation
- Report generation
- Event-driven analytics

**Endpoints:**
- POST `/api/v1/metrics` - Record metric
- GET `/api/v1/metrics` - Get metrics
- GET `/api/v1/dashboard` - Get dashboard metrics
- POST `/api/v1/reports` - Generate report

## Shared Libraries

### Events (`services/shared/events/`)
Domain events for inter-service communication:
- `UserCreatedEvent`, `UserLoginEvent`
- `NavigationSolutionComputedEvent`, `INSDriftDetectedEvent`
- `SimulationStartedEvent`, `SimulationCompletedEvent`
- `MetricRecordedEvent`, `DashboardUpdatedEvent`

### Event Bus (`services/shared/utils/event_bus.py`)
Redis Pub/Sub-based event bus for async communication.

## Architecture

```
┌─────────────────┐
│   Auth Service  │ (8001)
│   - Users       │
│   - Orgs        │
└────────┬────────┘
         │
         │ Events (Redis Pub/Sub)
         │
┌────────▼────────┐   ┌──────────────────┐   ┌──────────────────┐
│ Navigation Svc  │   │ Simulation Svc   │   │ Analytics Svc    │
│ (8002)          │   │ (8003)           │   │ (8004)           │
│ - INS/DVL       │   │ - Missions       │   │ - Metrics        │
│ - Acoustic      │   │ - Simulations    │   │ - Dashboards     │
└─────────────────┘   └──────────────────┘   └──────────────────┘
         │                     │                       │
         └──────────┬──────────┴───────────────────────┘
                    │
            ┌───────▼────────┐
            │  Event Bus     │
            │  (Redis)       │
            └────────────────┘
```

## Database per Service

Each service has its own PostgreSQL database:
- `auth_db` (port 5433)
- `navigation_db` (port 5434)
- `simulation_db` (port 5435)
- `analytics_db` (port 5436)

## Running Locally

```bash
# Start all microservices
cd services
docker-compose -f docker-compose.microservices.yml up -d

# View logs
docker-compose -f docker-compose.microservices.yml logs -f

# Stop all services
docker-compose -f docker-compose.microservices.yml down
```

## Testing Services

```bash
# Auth Service
curl http://localhost:8001/health

# Navigation Service
curl http://localhost:8002/health

# Simulation Service
curl http://localhost:8003/health

# Analytics Service
curl http://localhost:8004/health
```

## Event-Driven Communication

Services communicate asynchronously via events:

1. **User Created** → Analytics records user signup metric
2. **Simulation Completed** → Analytics records completion metric
3. **Navigation Solution** → Analytics records position error

## Next Steps

- **Session 2**: Replace Redis Pub/Sub with Apache Kafka
- **Session 3**: Add Istio service mesh for mTLS and observability
- **Session 4**: Deploy Kong API Gateway for unified API management
- **Session 5**: Implement TimescaleDB for time-series sensor data

## Development

Each service is independently deployable and scalable. Services share:
- Event schemas (`services/shared/events/`)
- Utility libraries (`services/shared/utils/`)
- Common patterns (FastAPI, SQLAlchemy, async/await)

For production deployment, use Kubernetes manifests in `/k8s-microservices/`.
