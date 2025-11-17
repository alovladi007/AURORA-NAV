# AURORA-NAV Enterprise - Architecture

## Overview

AURORA-NAV Enterprise is a full-stack web application for simulating and analyzing autonomous underwater vehicle (AUV) navigation in GPS-denied environments. The platform uses multi-sensor fusion techniques to achieve sub-meter positioning accuracy.

## Technology Stack

### Backend
- **Framework**: FastAPI 0.109+
- **Database**: PostgreSQL 15 with PostGIS extension
- **ORM**: SQLAlchemy 2.x
- **Authentication**: JWT with refresh tokens (argon2 password hashing)
- **Task Queue**: Celery with Redis
- **Migrations**: Alembic

### Frontend
- **Framework**: Next.js 14 (React 18)
- **Language**: TypeScript
- **Styling**: TailwindCSS
- **State Management**: React Query (TanStack Query)
- **API Client**: Axios with interceptors

### DevOps
- **Containerization**: Docker + Docker Compose
- **CI/CD**: GitHub Actions (planned)
- **Testing**: pytest (backend), vitest (frontend, planned)

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                         Frontend                            │
│                      (Next.js/React)                        │
│                                                             │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │  Auth    │  │  Org     │  │ Project  │  │ Mission  │  │
│  │  Pages   │  │Dashboard │  │  Views   │  │  Views   │  │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘  │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │           API Client (Axios + React Query)           │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            │ HTTPS/REST
                            │
┌─────────────────────────────────────────────────────────────┐
│                      Backend (FastAPI)                      │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │                    API Routes                        │  │
│  │  /auth  /organizations  /projects  /missions  /runs  │  │
│  └──────────────────────────────────────────────────────┘  │
│                            │                                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │   Security  │  │  Business   │  │ Simulation  │        │
│  │   (JWT)     │  │   Logic     │  │   Engine    │        │
│  └─────────────┘  └─────────────┘  └─────────────┘        │
│                            │                                │
│  ┌──────────────────────────────────────────────────────┐  │
│  │              SQLAlchemy ORM                          │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            │
        ┌───────────────────┴───────────────────┐
        │                                       │
┌───────▼──────┐                       ┌────────▼─────┐
│  PostgreSQL  │                       │    Redis     │
│  (+ PostGIS) │                       │   (Celery)   │
└──────────────┘                       └──────────────┘
```

## Data Model

### Multi-Tenant Architecture

The system uses organization-based multi-tenancy:

```
User ──┬── Membership ─── Organization ─── Project ─── Mission ─── SimulationRun
       │        │
       │        └── Role (ADMIN, ENGINEER, VIEWER)
       │
       └── Created Projects
```

### Entity Relationships

**Users**
- Unique email
- Hashed password (argon2)
- Can belong to multiple organizations
- Optional superadmin flag

**Organizations**
- Tenant entity
- Has members with roles
- Owns projects
- Billing tier (FREE, PROFESSIONAL, ENTERPRISE)

**Memberships**
- Links users to organizations
- Defines role within organization
- Roles: ADMIN, ENGINEER, VIEWER

**Projects**
- Belongs to one organization
- Contains multiple missions
- Has creator reference

**Missions**
- Belongs to one project
- Defines vehicle, sensors, waypoints
- Configuration stored as JSON

**SimulationRuns**
- Execution of a mission
- Stores status, parameters, results
- Can be SINGLE or MONTE_CARLO type

## Authentication Flow

1. **User Signup**: POST `/api/v1/auth/signup`
   - Creates user with hashed password
   - Returns user object

2. **User Login**: POST `/api/v1/auth/login`
   - Validates credentials
   - Returns access token (30 min) and refresh token (7 days)

3. **Access Protected Resource**:
   - Include `Authorization: Bearer <access_token>` header
   - Backend validates JWT and extracts user ID

4. **Token Refresh**: POST `/api/v1/auth/refresh`
   - Provide refresh token
   - Returns new access token

5. **Frontend Token Management**:
   - Stores tokens in localStorage
   - Axios interceptor adds token to requests
   - Automatically refreshes on 401 responses

## Authorization (RBAC)

### Organization-Scoped Permissions

All resources (projects, missions, simulation runs) are scoped to organizations. Permission checks:

1. Verify user has membership in organization
2. Check if role meets minimum requirement:
   - **ADMIN**: Full control (manage members, settings)
   - **ENGINEER**: Create/edit projects, run simulations, export data
   - **VIEWER**: Read-only access

### Permission Helpers

- `check_org_permission()`: Verify any access to org
- `require_org_admin()`: Require ADMIN role
- `require_org_engineer()`: Require ENGINEER or ADMIN role

### Special Cases

- **Superadmins**: Bypass all permission checks
- **Project Creators**: Referenced but not used for permissions (org-level RBAC only)

## API Design

### Versioning
- All endpoints prefixed with `/api/v1`
- Future versions can coexist

### RESTful Routes

Organizations:
- `GET /organizations` - List user's orgs
- `POST /organizations` - Create org
- `GET /organizations/{org_id}` - Get org details
- `PATCH /organizations/{org_id}` - Update org
- `DELETE /organizations/{org_id}` - Delete org
- `GET /organizations/{org_id}/members` - List members
- `POST /organizations/{org_id}/members` - Add member
- `PATCH /organizations/{org_id}/members/{membership_id}` - Update role
- `DELETE /organizations/{org_id}/members/{membership_id}` - Remove member

Projects:
- `GET /organizations/{org_id}/projects`
- `POST /organizations/{org_id}/projects`
- `GET /organizations/{org_id}/projects/{project_id}`
- `PATCH /organizations/{org_id}/projects/{project_id}`
- `DELETE /organizations/{org_id}/projects/{project_id}`

Missions:
- `GET /organizations/{org_id}/projects/{project_id}/missions`
- `POST /organizations/{org_id}/projects/{project_id}/missions`
- `GET /organizations/{org_id}/projects/{project_id}/missions/{mission_id}`
- `PATCH /organizations/{org_id}/projects/{project_id}/missions/{mission_id}`
- `DELETE /organizations/{org_id}/projects/{project_id}/missions/{mission_id}`

Simulation Runs:
- `GET /organizations/{org_id}/projects/{project_id}/missions/{mission_id}/runs`
- `POST /organizations/{org_id}/projects/{project_id}/missions/{mission_id}/runs`
- `GET /organizations/{org_id}/projects/{project_id}/missions/{mission_id}/runs/{run_id}`
- `PATCH /organizations/{org_id}/projects/{project_id}/missions/{mission_id}/runs/{run_id}`
- `DELETE /organizations/{org_id}/projects/{project_id}/missions/{mission_id}/runs/{run_id}`

### Response Formats

**Success Response**:
```json
{
  "id": 1,
  "name": "Project Alpha",
  "description": "Test project",
  "created_at": "2025-01-17T12:00:00Z",
  ...
}
```

**Error Response**:
```json
{
  "error": "Validation error",
  "detail": "Email already exists"
}
```

## Frontend Architecture

### App Structure (Next.js 14 App Router)

```
src/
├── app/
│   ├── page.tsx                 # Home (redirects)
│   ├── login/page.tsx           # Login page
│   ├── signup/page.tsx          # Signup page
│   └── orgs/
│       ├── page.tsx             # Orgs list
│       └── [orgId]/
│           └── page.tsx         # Org dashboard
├── components/                  # Reusable components
├── lib/
│   ├── api.ts                   # API client
│   └── auth-context.tsx         # Auth context provider
└── types/
    └── api.ts                   # TypeScript types
```

### State Management

- **Server State**: React Query (TanStack Query)
  - Caching, refetching, background updates
  - Query keys: `['organizations']`, `['projects', orgId]`, etc.

- **Auth State**: React Context
  - Current user
  - Login/logout methods
  - Loading state

### Routing

Next.js 14 App Router with dynamic segments:
- `/orgs` → List organizations
- `/orgs/[orgId]` → Organization dashboard
- `/orgs/[orgId]/projects/[projectId]` → Project details
- `/orgs/[orgId]/projects/[projectId]/missions/[missionId]` → Mission details

## Database Schema

### Core Tables

**users**
- `id` (PK, auto-increment)
- `email` (unique, indexed)
- `full_name`
- `password_hash`
- `is_active`
- `is_superadmin`
- `created_at`, `updated_at`

**organizations**
- `id` (PK)
- `name`
- `slug` (unique, indexed)
- `billing_tier` (enum)
- `created_at`, `updated_at`

**memberships**
- `id` (PK)
- `user_id` (FK → users, CASCADE)
- `organization_id` (FK → organizations, CASCADE)
- `role` (enum: ADMIN, ENGINEER, VIEWER)
- `created_at`, `updated_at`
- Unique constraint: (user_id, organization_id)

**projects**
- `id` (PK)
- `organization_id` (FK → organizations, CASCADE, indexed)
- `name`
- `description`
- `created_by` (FK → users, SET NULL)
- `created_at`, `updated_at`

**missions**
- `id` (PK)
- `project_id` (FK → projects, CASCADE, indexed)
- `name`
- `description`
- `vehicle_model`
- `environment_config` (JSON)
- `sensor_config` (JSON)
- `waypoints` (JSON)
- `mission_duration_estimate_s`
- `created_at`, `updated_at`

**simulation_runs**
- `id` (PK)
- `mission_id` (FK → missions, CASCADE, indexed)
- `simulation_type` (enum: SINGLE, MONTE_CARLO)
- `status` (enum: PENDING, RUNNING, COMPLETED, FAILED, CANCELLED)
- `started_at`, `completed_at`
- `parameters` (JSON)
- `results_location`
- `summary_metrics` (JSON)
- `error_message`
- `created_at`, `updated_at`

## Security Considerations

### Password Security
- Argon2 hashing (via passlib)
- Minimum 8 characters
- Never stored or logged in plain text

### JWT Tokens
- Access token: 30 minutes expiry
- Refresh token: 7 days expiry
- HS256 algorithm (symmetric)
- Secret key from environment

### CORS
- Configurable allowed origins
- Credentials allowed
- All methods and headers allowed (development)

### Input Validation
- Pydantic schemas validate all inputs
- SQL injection prevented by SQLAlchemy
- XSS prevented by React escaping

### Rate Limiting
- Placeholder for future implementation
- Should add per-IP and per-user limits

## Scalability Considerations

### Current Design (MVP)
- Single backend instance
- PostgreSQL with connection pooling
- Redis for task queue
- Stateless API (JWT tokens)

### Future Scaling
- **Horizontal Backend Scaling**:
  - Load balancer (nginx/ALB)
  - Multiple FastAPI instances
  - Shared PostgreSQL and Redis

- **Database Scaling**:
  - Read replicas
  - Connection pooling (PgBouncer)
  - Partitioning by organization

- **File Storage**:
  - Move from local to S3/Minio
  - Store simulation results externally

- **Caching**:
  - Redis cache layer
  - CDN for static assets

- **Async Processing**:
  - Celery workers for simulations
  - Progress tracking via WebSockets

## Deployment

### Development (Docker Compose)
```bash
make up
make migrate
# Access at localhost:3000
```

### Production (Planned)
- Kubernetes cluster
- Managed PostgreSQL (RDS/Cloud SQL)
- Managed Redis (ElastiCache/Cloud Memorystore)
- CDN for frontend (CloudFront/Cloud CDN)
- Secrets management (AWS Secrets Manager/Vault)

## Monitoring and Logging

### Planned
- **Logging**: Structured JSON logs (Loguru)
- **Metrics**: Prometheus + Grafana
- **Tracing**: OpenTelemetry
- **Error Tracking**: Sentry
- **Uptime**: Health check endpoints

## Next Steps for Development

Phase 2: Simulation Engine
- Implement INS drift simulator
- Add DVL aiding model
- Build LBL positioning
- Create 15-state EKF

Phase 3: Interactive Tools
- Mission planner UI
- Real-time visualization
- GDOP calculator
- Monte Carlo runner

Phase 4: Production Readiness
- Comprehensive testing
- Performance optimization
- Security audit
- Documentation completion
