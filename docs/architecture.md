# AURORA-NAV Enterprise Architecture

## System Overview

AURORA-NAV is a full-stack SaaS platform for undersea navigation and cross-domain communications simulation. The platform enables multi-tenant organizations to design, simulate, and analyze autonomous underwater vehicle (AUV) missions with comprehensive navigation and communications modeling.

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                         Client Layer                             │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  Next.js 14 Frontend (TypeScript + React)                │   │
│  │  - App Router with Server Components                     │   │
│  │  - TailwindCSS + shadcn/ui Components                   │   │
│  │  - Plotly.js for Interactive Visualizations             │   │
│  │  - React Query for State Management                     │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              │ HTTPS/REST API
                              │ JWT Authentication
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                        API Gateway Layer                         │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  FastAPI Backend (Python 3.11+)                          │   │
│  │  - RESTful API Endpoints                                 │   │
│  │  - JWT Token Management (Access + Refresh)              │   │
│  │  - Role-Based Access Control (RBAC)                     │   │
│  │  - Multi-Tenant Organization Isolation                  │   │
│  │  - Pydantic Request/Response Validation                 │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     Business Logic Layer                         │
│  ┌────────────────┬────────────────┬────────────────────────┐   │
│  │  Navigation    │ Communications │  Mission Planning      │   │
│  │  Simulations   │  Simulations   │  & Multi-AUV          │   │
│  │  (sim/)        │  (sim/comms/)  │  (sim/)               │   │
│  └────────────────┴────────────────┴────────────────────────┘   │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  Simulation Modules (NumPy/SciPy)                        │   │
│  │  - INS, DVL, LBL, USBL, TAN, EKF                        │   │
│  │  - Modulation, Channel Models, OFDM, MAC, FEC          │   │
│  │  - Multi-AUV Networks, Ocean Environment               │   │
│  │  - Monte Carlo Analysis, Allan Variance                │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                       Data Access Layer                          │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  SQLAlchemy 2.x ORM                                      │   │
│  │  - Alembic Migrations                                    │   │
│  │  - Database Models (14 tables)                           │   │
│  │  - Relationship Management                               │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                        Persistence Layer                         │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  PostgreSQL 15+                                          │   │
│  │  - Multi-tenant data isolation                           │   │
│  │  - JSONB for flexible metadata                          │   │
│  │  - Indexes for performance                              │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

## Component Architecture

### Frontend (Next.js 14)

**Structure:**
```
frontend/src/
├── app/                    # App Router pages
│   ├── (auth)/            # Authentication pages
│   │   ├── login/
│   │   └── signup/
│   ├── orgs/              # Organization pages
│   │   └── [orgId]/
│   │       ├── dashboard/ # Organization dashboard
│   │       ├── projects/  # Projects management
│   │       └── settings/  # Organization settings
│   ├── demos/             # Interactive demos
│   │   ├── nav/           # Navigation demos
│   │   │   ├── ins/       # INS drift simulator
│   │   │   ├── dvl/       # DVL aiding comparison
│   │   │   ├── lbl/       # LBL positioning + GDOP
│   │   │   ├── ekf/       # EKF sensor fusion
│   │   │   ├── tan/       # Terrain-aided navigation
│   │   │   ├── usbl/      # USBL positioning
│   │   │   ├── monte-carlo/ # Monte Carlo analysis
│   │   │   └── imu/       # IMU characterization
│   │   └── comms/         # Communications demos
│   │       ├── modulation/    # Modulation & BER
│   │       ├── channel/       # Channel model
│   │       ├── ofdm/          # OFDM modem
│   │       ├── optical/       # Optical link
│   │       ├── fec/           # Forward error correction
│   │       ├── spectrum/      # Spectrum sensing
│   │       ├── mac/           # MAC protocols
│   │       ├── relay/         # RF relay buoy
│   │       ├── lpi/           # LPI waveforms
│   │       ├── link-budget/   # Link budget tool
│   │       ├── doppler/       # Doppler estimation
│   │       └── routing/       # Network routing
│   └── layout.tsx         # Root layout
├── components/            # Reusable components
│   └── ui/               # shadcn/ui components
├── lib/                  # Utilities
└── hooks/                # Custom React hooks
```

**Key Technologies:**
- **Next.js 14**: React framework with App Router
- **TypeScript**: Type-safe development
- **TailwindCSS**: Utility-first styling
- **shadcn/ui**: Component library
- **Plotly.js**: Interactive charts and visualizations
- **React Query**: Server state management

## Security Architecture

### Authentication Flow

1. **Registration & Login:**
   - Password hashed with bcrypt
   - JWT access token (15 min expiry)
   - JWT refresh token (7 day expiry)

2. **Request Authorization:**
   - Access token in Authorization header
   - Token validated and decoded
   - Permissions checked via RBAC

### Multi-Tenant Isolation

**Organization-Based Access Control:**
- Data segregated by organization_id
- Middleware validates user membership
- Role-based permissions (owner, admin, member, viewer)

## Technology Stack Summary

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Frontend | Next.js 14 | React framework |
| | TypeScript | Type safety |
| | Plotly.js | Visualizations |
| Backend | FastAPI | API framework |
| | SQLAlchemy 2.x | ORM |
| Database | PostgreSQL 15+ | Persistence |
| Simulation | NumPy/SciPy | Numerical computing |
| Auth | JWT | Authentication |
