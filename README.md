# AURORA-NAV Enterprise

**Advanced Multi-Sensor Fusion Framework for Autonomous Underwater Vehicles (AUVs)**

AURORA-NAV is an enterprise-grade simulation and analysis platform for autonomous underwater vehicles operating in GPS-denied environments. It integrates inertial navigation (INS), Doppler Velocity Log (DVL), LBL/USBL acoustic positioning, terrain-aided navigation (TAN), and advanced sensor fusion into a unified Extended Kalman Filter (EKF).

## 🚀 Implementation Status

### ✅ Backend (100% Complete)
- **Navigation Simulation Modules** (100%)
  - INS, DVL, LBL, USBL, TAN, EKF, Monte Carlo, Allan Variance
- **Communications Simulation Modules** (100%)
  - Modulation Schemes (BPSK, QPSK, 8-PSK, QAM16/64/256)
  - Underwater Acoustic Channel Model
  - OFDM Acoustic Modem
  - Channel Coding (Reed-Solomon, Convolutional)
  - MAC Protocols (ALOHA, CSMA/CA, TDMA)
  - Spectrum Sensing
  - RF Relay Buoy Gateway
  - LPI Waveforms (DSSS, FHSS, LFM Chirp)
  - System Designer (Automated Configuration)
  - Channel Estimator (LS/MMSE)
  - Waveform Logger (GNU Radio, HDF5)
  - Network Routing (Flooding, Dijkstra, VBF, DBR, DSR)
- **Machine Learning Models** (100%)
  - Underwater Channel Predictor (LSTM)
  - INS Error Corrector (Multi-input CNN)
  - Sensor Anomaly Detector (Autoencoder)
  - Training/inference API endpoints
  - Synthetic data generation
- **Mission Planning & Multi-AUV** (100%)
  - Waypoint Generation (Lawnmower, Spiral)
  - GDOP Heatmaps
  - Coverage Analysis
  - Multi-AUV Networks
  - Ocean Environment Models
- **API Endpoints** (100%)
  - Authentication (JWT)
  - Organizations, Projects, Missions
  - Simulation Execution
  - Communications Demos
  - Machine Learning Inference
- **Database Models** (100%)
  - 14 tables with relationships
  - Alembic migrations

### ✅ Frontend (85% Complete)
- **Authentication** (100%)
  - Login, Signup pages
- **Organization Management** (100%)
  - Dashboard with KPIs
  - Projects Management UI
- **Navigation Demos** (100%) - 8 interactive demos
  - ✅ INS Drift Simulator
  - ✅ DVL Velocity Measurements
  - ✅ LBL Acoustic Positioning
  - ✅ Extended Kalman Filter Fusion
  - ✅ Terrain-Aided Navigation (TAN)
  - ✅ USBL Positioning
  - ✅ Monte Carlo Uncertainty Analysis
  - ✅ IMU Characterization
- **Communications Demos** (100%) - 11 interactive demos
  - ✅ Modulation Schemes & BER
  - ✅ OFDM Transmission
  - ✅ MAC Protocol Comparison
  - ✅ Link Budget Calculator
  - ✅ Channel Model & Multipath
  - ✅ Forward Error Correction (FEC)
  - ✅ Spectrum Sensing
  - ✅ RF Relay Buoy Gateway
  - ✅ LPI Waveforms (DSSS, FHSS, Chirp)
  - ✅ Doppler Effect Analysis
  - ✅ Network Routing Protocols
- **Machine Learning Demos** (100%) - 4 interactive demos
  - ✅ Underwater Channel Prediction (LSTM)
  - ✅ INS Error Correction (CNN)
  - ✅ Sensor Anomaly Detection (Autoencoder)
  - ✅ ML Model Overview & Documentation

### ✅ Testing (60% Complete)
- **Backend Tests** (60%)
  - ✅ INS module tests (150+ lines)
  - ✅ DVL module tests (200+ lines)
  - ✅ Modulation tests (200+ lines)
  - ✅ API integration tests (600+ lines, all endpoints)
  - ✅ Communications module tests (900+ lines, OFDM, coding, MAC, routing)
  - ✅ Pytest fixtures and configuration
  - ⏸️ ML model tests
  - ⏸️ End-to-end workflow tests
- **Frontend Tests** (40%)
  - ✅ Jest + React Testing Library setup
  - ✅ Component tests (Button, Card)
  - ✅ Page tests (Demos overview)
  - ⏸️ Additional component tests
  - ⏸️ E2E tests with Playwright

### ✅ Documentation (95% Complete)
- ✅ Architecture documentation
- ✅ README with quick start
- ✅ Navigation Theory Guide (400+ lines, complete mathematical foundations)
- ✅ Communications Theory Guide (450+ lines, underwater acoustics, protocols)
- ✅ API Reference (350+ lines, all endpoints with examples)
- ✅ User Guide (750+ lines, end-user documentation for all demos)
- ✅ Deployment Guide (1350+ lines, Docker, K8s, security, monitoring, scaling)
- ⏸️ Contributing guide (final documentation piece)

### Enterprise Features (0% Complete)
- ⏸️ Celery background workers
- ⏸️ Audit logging
- ⏸️ CI/CD pipeline

## Features

### Navigation & Sensor Fusion
- **Multi-Sensor Fusion**: INS, DVL, LBL, USBL, TAN, and pressure sensors
- **15-State Extended Kalman Filter**: Real-time sensor fusion with sub-meter accuracy
- **Monte Carlo Simulations**: Statistical performance analysis with CEP bounds
- **Mission Planning**: Pre-mission uncertainty prediction and optimization
- **GDOP Analysis**: Acoustic transponder geometry optimization
- **Terrain-Aided Navigation**: Bathymetric map correlation for position correction

### Underwater Communications
- **Adaptive Modulation**: BPSK, QPSK, 8-PSK, QAM16/64/256 with BER analysis
- **OFDM Acoustic Modem**: Frequency-diverse transmission for multipath channels
- **Channel Coding**: Reed-Solomon, Convolutional FEC for error correction
- **MAC Protocols**: ALOHA, CSMA/CA, TDMA with throughput analysis
- **Network Routing**: Flooding, Dijkstra, VBF, DBR for multi-hop networks
- **LPI Waveforms**: DSSS, FHSS, LFM Chirp for covert communications
- **Spectrum Sensing**: Cognitive radio and dynamic spectrum access

### Machine Learning
- **Channel Prediction**: LSTM-based forecasting of acoustic channel states
- **INS Error Correction**: Multi-input CNN for learning systematic drift patterns
- **Anomaly Detection**: Autoencoder for real-time sensor fault detection
- **Synthetic Training Data**: Automated generation for model training
- **API Integration**: REST endpoints for inference and training

### Platform & Infrastructure
- **Multi-Tenant Architecture**: Organization-based access control
- **Role-Based Access Control**: ADMIN, ENGINEER, VIEWER roles
- **Interactive Dashboards**: Real-time visualization with Plotly.js
- **23 Interactive Demos**: Hands-on learning for all subsystems

## Performance Targets

- Position drift: < 0.5% of distance traveled
- Acoustic positioning CEP: < 2 m
- Navigation update rate: up to 10 Hz

## Tech Stack

### Backend
- Python 3.11+
- FastAPI
- PostgreSQL + PostGIS
- SQLAlchemy 2.x
- Celery + Redis
- JWT authentication

### Frontend
- Next.js 14 (React, TypeScript)
- TailwindCSS
- React Query (TanStack Query)
- Plotly.js for visualization

### DevOps
- Docker + Docker Compose
- GitHub Actions CI
- pytest + vitest

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Node.js 18+ (for local frontend development)
- Python 3.11+ (for local backend development)

### Running with Docker Compose (Recommended)

1. Clone the repository:
```bash
git clone <repository-url>
cd AURORA-NAV
```

2. Create environment files:
```bash
# Backend environment
cp backend/.env.example backend/.env

# Frontend environment
cp frontend/.env.example frontend/.env
```

3. Start all services:
```bash
docker-compose up --build
```

4. Run database migrations:
```bash
docker-compose exec backend alembic upgrade head
```

5. Access the application:
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Documentation: http://localhost:8000/docs

### Local Development

#### Backend

1. Navigate to backend directory:
```bash
cd backend
```

2. Create virtual environment and install dependencies:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -e ".[dev]"
```

3. Set up environment variables:
```bash
cp .env.example .env
# Edit .env with your local settings
```

4. Start PostgreSQL (via Docker):
```bash
docker run -d \
  --name aurora-postgres \
  -e POSTGRES_USER=aurora \
  -e POSTGRES_PASSWORD=aurora_dev \
  -e POSTGRES_DB=aurora_nav \
  -p 5432:5432 \
  postgis/postgis:15-3.3
```

5. Run migrations:
```bash
alembic upgrade head
```

6. Start the backend server:
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### Frontend

1. Navigate to frontend directory:
```bash
cd frontend
```

2. Install dependencies:
```bash
npm install
```

3. Set up environment variables:
```bash
cp .env.example .env.local
# Edit .env.local with your settings
```

4. Start the development server:
```bash
npm run dev
```

5. Open http://localhost:3000 in your browser

## Project Structure

```
aurora-nav-enterprise/
├── backend/
│   ├── app/
│   │   ├── core/           # Config, security, logging, utils
│   │   ├── api/            # REST endpoints, routers
│   │   ├── models/         # SQLAlchemy ORM models
│   │   ├── schemas/        # Pydantic schemas
│   │   ├── services/       # Business logic
│   │   ├── sim/            # Simulation engine
│   │   └── workers/        # Celery tasks
│   ├── alembic/            # Database migrations
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── app/            # Next.js app routes
│   │   ├── components/     # React components
│   │   ├── lib/            # Utilities and API clients
│   │   ├── hooks/          # Custom React hooks
│   │   └── types/          # TypeScript types
│   ├── package.json
│   └── Dockerfile
├── devops/
│   └── docker-compose.yml
├── docs/
└── README.md
```

## Architecture

### Multi-Tenant Model

- **Organizations**: Top-level tenant entities
- **Users**: Can belong to multiple organizations
- **Memberships**: Link users to organizations with roles
- **Projects**: Organization-scoped containers for missions
- **Missions**: Define vehicle, sensors, waypoints, and scenarios
- **Simulation Runs**: Execution instances with results

### Role-Based Access Control

- **ADMIN**: Manage users, organization settings
- **ENGINEER**: Create/edit projects, run simulations, export data
- **VIEWER**: Read-only access to assigned projects

## API Documentation

Once the backend is running, visit:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Database Migrations

Create a new migration:
```bash
cd backend
alembic revision --autogenerate -m "Description of changes"
```

Apply migrations:
```bash
alembic upgrade head
```

Rollback last migration:
```bash
alembic downgrade -1
```

## Testing

### Backend Tests
```bash
cd backend
pytest
```

### Frontend Tests
```bash
cd frontend
npm test
```

## Environment Variables

### Backend (.env)

```env
# Database
DATABASE_URL=postgresql://aurora:aurora_dev@localhost:5432/aurora_nav

# Security
SECRET_KEY=your-secret-key-here-change-in-production
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

# CORS
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

# Redis (for Celery)
REDIS_URL=redis://localhost:6379/0

# Environment
ENVIRONMENT=development
```

### Frontend (.env.local)

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines.

## Documentation

- [Architecture Guide](docs/architecture.md)
- [Theory Guide](docs/theory-guide.md)
- [API Reference](docs/api-reference.md)
- [User Guide](docs/user-guide.md)

## License

Proprietary - Enterprise License

## Support

For support and questions, contact: support@aurora-nav.example.com
