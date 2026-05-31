# AURORA-NAV Platform — Comprehensive Gap Analysis & Implementation Plan

**Date:** 2026-05-31
**Author:** Automated platform audit
**Scope:** Full repository — backend, frontend, microservices, integration layer, infrastructure, CI/CD, documentation
**Verdict:** Strong monolithic core; the "enterprise integration" and "multi-cloud" layers are largely aspirational scaffolding, not working code.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Methodology](#2-methodology)
3. [Current State Assessment (Component by Component)](#3-current-state-assessment-component-by-component)
4. [Gap Analysis (by Severity)](#4-gap-analysis-by-severity)
5. [Integration Point Map](#5-integration-point-map)
6. [Detailed Implementation Plan (Phased)](#6-detailed-implementation-plan-phased)
7. [Resource Requirements](#7-resource-requirements)
8. [Success Metrics](#8-success-metrics)
9. [Appendix: File-Level Findings](#9-appendix-file-level-findings)

---

## 1. Executive Summary

AURORA-NAV is a multi-sensor fusion / underwater-acoustic-communications simulation platform. The repository contains roughly **165 Python files (~31k LOC backend + services)** and **~52 TypeScript/TSX files (~12.5k LOC frontend)**, plus extensive infrastructure manifests and 34 markdown documents.

### The honest picture

The platform is **two products glued together by README claims**:

1. **A genuinely substantial monolith** (`backend/` + `frontend/`). The FastAPI backend has real, working simulation physics (INS, DVL, EKF, LBL, USBL, TAN, Monte-Carlo, Allan variance, OFDM acoustic modem, modulation, channel coding, MAC protocols, link budget, ML anomaly detection / INS correction). The Next.js frontend has ~33 pages, auth context, charting, and UI components. This part is ~70% of a real MVP.

2. **An "enterprise" layer that does not actually run** (`services/`, `integration/`, `k8s/`, `helm/`, `terraform/gcp`, `terraform/azure`, Kafka/Istio/Flink/MLOps). The microservices are simplified re-implementations that duplicate (worse) what the monolith already does. The integration layer (`integration/`) is **never imported by any running code** — its "wiring" exists only inside Python comments. Multi-cloud Terraform for GCP and Azure contains **zero files**.

The READMEs claim "100% integration completion," "fully connected," and "production-ready SaaS." **This is false.** The monolith and the microservices share no runtime connection; events are never published; sensor data is never streamed to TimescaleDB; the frontend never talks to a microservice.

### Severity headline counts

| Severity | Count | Examples |
|---|---|---|
| **P0 — Blocks basic operation** | 6 | Broken Alembic migration chain; frontend auth contract mismatch; ~20 frontend→backend endpoint URL mismatches |
| **P1 — Core feature broken/missing** | 9 | Integration layer not wired; WebSocket never used by UI; `torch` imported but not a dependency; hardcoded `localhost:5002` in 2 pages |
| **P2 — Enterprise/scaling gaps** | 12 | Microservices are stubs; no service tests; empty GCP/Azure Terraform; k8s `:latest` images with no registry |
| **P3 — Polish / docs** | 8 | Misleading "100%" docs; missing demo data; no e2e tests |

### What "fully functioning" requires

To reach a genuinely deployable, end-to-end-working platform, the realistic path is:
- **Phase 0 (Critical Fixes, ~1.5 weeks):** Fix migrations, align all frontend/backend API contracts, fix auth flow, fix dependency manifests. Make the monolith demonstrably runnable end-to-end.
- **Phase 1 (Core Features, ~2 weeks):** Complete the simulation routes the UI expects, wire WebSocket live updates, expose TAN/USBL endpoints, add demo seed data.
- **Phase 2 (Integration, ~3 weeks):** Either *delete* the dead microservice/integration scaffolding **or** actually wire it (Kafka publisher, service bridge, TimescaleDB streaming) with tests. Recommend a decision gate here.
- **Phase 3 (Enterprise, ~3-4 weeks):** Real microservice logic, MLOps serving, Istio/Kong if pursued.
- **Phase 4 (Production Readiness, ~2-3 weeks):** Registry-pinned images, secrets, monitoring wired, security hardening, load testing, complete Terraform.

---

## 2. Methodology

The audit examined every top-level directory. For each file the assessment classifies status as:

- ✅ **FULLY IMPLEMENTED** — real working code with logic and (ideally) tests.
- ⚙️ **CONFIGURED / SCAFFOLDED** — config or class definitions exist but are not invoked at runtime, or are simplified placeholders.
- ❌ **DOCUMENTED BUT MISSING** — referenced in docs/manifests but no working implementation.
- 🔗 **BROKEN INTEGRATION** — two components are supposed to connect but do not.

Findings were verified by grepping import graphs (e.g., confirming `integration/` is never imported), cross-referencing frontend `SIMULATION_API` URLs against backend route declarations, and tracing the Alembic revision chain.

---

## 3. Current State Assessment (Component by Component)

### 3.1 Backend Monolith (`backend/`) — mostly ✅

**Structure:** `app/api` (13 routers), `app/sim` (physics engines), `app/sim/comms` (14 comms modules), `app/ml` (3 ML modules), `app/models` (10 ORM models), `app/schemas`, `app/core`, `app/drivers`, `app/workers` (Celery).

**Working (✅):**
- FastAPI app (`app/main.py`) with CORS, rate limiting (slowapi), audit middleware, structured logging, global exception handler, and a real multi-dependency `/health` check (DB + Redis + Celery).
- 121 route handlers across routers. Endpoint counts: communications=27, simulations=14, hardware=13, ml=9, organizations=9, presets=8, simulation_runs=8, audit=6, missions=5, projects=5, auth=4, websocket=3.
- Simulation physics modules are real implementations: `ekf.py`, `ins.py`, `dvl.py`, `lbl.py`, `usbl.py`, `tan.py`, `imu.py`, `monte_carlo.py`, `allan_variance.py`, `svp.py`, `motion.py`, `ocean_environment.py`, `mission_planning.py`, `multi_auv_network.py`.
- Comms modules: `modulation_schemes.py`, `ofdm_acoustic_modem.py`, `channel_coding.py`, `mac_protocols.py`, `link_budget.py`, `underwater_channel.py`, `spectrum_sensing.py`, `rf_relay_buoy.py`, `lpi_waveforms.py`, `network_routing.py`, `channel_estimator.py`, `system_designer.py`.
- ML modules (`anomaly_detection.py`, `ins_error_correction.py`, `__init__.py` channel predictor) ~1,471 LOC with graceful TF/torch import guards.
- Auth/security (JWT access + refresh, bcrypt hashing), RBAC permissions, audit logging with DB model + migration, Redis cache, storage abstraction.
- Celery worker + beat (`app/workers`).
- 5 backend test files, **113 test functions** total (api_integration=30, comms_modules=32, modulation=25, dvl=14, ins=12).

**Broken / Gaps (❌ / 🔗):**
- **P0 — Alembic chain is broken.** `20250117_initial_migration.py` declares `revision = '001_initial'`, but `20250117_add_communications_models.py` declares `down_revision = '20250117_initial_migration'` (the *filename*, not the revision id). `alembic upgrade head` will fail with "Can't locate revision identified by '20250117_initial_migration'." This blocks DB setup from scratch.
- `torch` is imported in `app/ml/__init__.py` / `anomaly_detection.py` / `ins_error_correction.py` but only `tensorflow>=2.13.0` is in `pyproject.toml`. ML paths relying on torch fail unless TF fallbacks fully cover them.
- Several `app/sim` modules contain placeholder/TODO markers (`export.py`, `monte_carlo.py`, `runner.py`, `multi_auv_network.py`, comms `ofdm_acoustic_modem.py`, `channel_coding.py`, `waveform_logger.py`) — need review for completeness.
- TAN and USBL physics exist (`tan.py`, `usbl.py`) but are **not exposed via the simulation router** under the paths the frontend expects (`/simulations/run/tan`, `/simulations/run/usbl`).

### 3.2 Frontend (`frontend/`) — partially ✅, contract-broken 🔗

**Structure:** Next.js App Router, ~33 `page.tsx` files, auth context, API client (`lib/api-config.ts`), Plotly charts, shadcn-style UI components, middleware, Jest config.

**Working (✅):**
- Centralized API client with token handling (`apiGet/Post/Put/Delete`, `APIError`, `handleAPIError`).
- Auth context provider; login/signup pages; org/project/dashboard pages; ~25 simulation pages with forms + charts.
- 3 frontend test files (UI button, card, simulations page).

**Broken / Gaps (P0/P1 — 🔗):**
- **Auth contract mismatch (P0):**
  - `auth-context.tsx` `login()` reads `response.user` and `response.refresh_token`, but backend `POST /auth/login` returns `Token { access_token, refresh_token }` with **no `user` field** → `setUser(undefined)`.
  - `signup()` expects `{ access_token, refresh_token, user }` but backend `POST /auth/signup` returns `UserResponse` only (no tokens) → signup never authenticates.
  - `loadUser()` calls `apiPost(AUTH.ME, {})` but backend `/auth/me` is a **GET** → 405.
- **~20 simulation endpoint URL mismatches (P0):** `lib/api-config.ts` `SIMULATION_API` points at paths the backend does not serve. Confirmed mismatches:
  - `EKF_FUSION → /simulations/run/ekf-fusion` but backend route is `/simulations/run/full-fusion`.
  - `ALLAN_VARIANCE → /simulations/run/allan-variance` but backend is `/simulations/analyze/allan-variance`.
  - `TAN_CORRELATION → /simulations/run/tan`, `USBL_POSITIONING → /simulations/run/usbl`, `IMU_CHARACTERIZATION → /simulations/run/imu-characterization` — **no such backend routes exist**.
  - Comms: frontend `MODULATION → /communications/modulation` (backend `/communications/modulation/simulate`), `OFDM → /communications/ofdm` (backend `/ofdm/simulate`), `MAC → /communications/mac` (backend `/mac/simulate`), `CHANNEL → /communications/channel` (backend `/channel/underwater/...`), `FEC → /communications/fec` (backend `/coding/compare-ber`), `SPECTRUM → /communications/spectrum-sensing` (backend `/spectrum/sense`), `RELAY → /communications/relay-buoy` (backend `/relay-buoy/simulate`).
  - `LPI_WAVEFORMS`, `DOPPLER`, `ROUTING` — **no backend routes exist at all**.
- **Hardcoded wrong host (P1):** `orgs/[orgId]/projects/page.tsx` and `orgs/[orgId]/dashboard/page.tsx` fetch `http://localhost:5002/...` while the entire rest of the app uses `http://localhost:8000`. These pages will never load data. The dashboard also calls `/api/v1/organizations/{id}/dashboard`, which does not exist in the backend.
- **5 simulation pages make zero API calls (P2):** `comms/lpi`, `comms/doppler`, `comms/routing`, `nav/tan`, `nav/usbl` contain no `fetch`/`apiPost`/`apiGet` — they render UI with client-side mock/static data only. Documented as features, not functionally wired.
- **WebSocket unused (P1):** backend exposes a WebSocket router (`app/api/websocket.py`, 3 endpoints) but the frontend has **no `WebSocket`/`ws://` usage anywhere** — live mission/simulation telemetry is not consumed.

### 3.3 Microservices (`services/`) — ⚙️ stubs, not integrated

Four services (`auth`, `navigation`, `simulation`, `analytics`) + `shared/` events/utils. Each ~400-650 LOC.

- **navigation-service** (`services/navigation-service/app/services/navigation.py`): `compute_navigation_solution` returns a hardcoded `position=[0,0,depth]`, attitude = raw gyro; `compute_acoustic_fix` returns the **centroid** of beacons with a hardcoded `gdop=2.5` ("Placeholder"). These are toy implementations vastly inferior to the monolith's real `ekf.py`/`usbl.py`/`lbl.py`.
- **No service has any tests.** `find services -name 'test_*.py'` → none.
- Services publish events to an event bus (`shared/utils/event_bus.py`, `kafka_bus.py`), but **the monolith never consumes or produces these events**, and the frontend never calls these services.
- `services/docker-compose.microservices.yml` and `docker-compose.integrated.yml` stand them up with separate per-service Postgres DBs, but there is no API gateway routing live traffic to them from the actual app.

**Conclusion:** The microservices are a parallel, lower-fidelity copy of the monolith with no production consumer. They are scaffolding.

### 3.4 Integration Layer (`integration/`) — ❌ dead code (226 LOC, 0 wired)

- `adapters/service_bridge.py`: `ServiceBridge` class to route monolith→microservice. **Never imported.** The wiring is shown only inside a trailing comment block (`# Add to backend/app/main.py: ...`).
- `middleware/kafka_publisher.py`: `EventPublisher` using `confluent_kafka`. **Never imported.** `confluent_kafka` is not in `backend/pyproject.toml`. Wiring again exists only in a docstring comment.
- `bridges/timescale_writer.py`: `TimescaleIntegration` batching IMU rows to TimescaleDB via `asyncpg`. **Never imported.** `_flush()` only handles `'imu'` sensor type; all other sensor types are silently dropped. Integration shown only in a comment.
- Confirmed: `grep "from integration" backend/` → **nothing**. `KAFKA_BOOTSTRAP_SERVERS`/`AUTH_SERVICE_URL` env vars set in `docker-compose.integrated.yml` are never read by backend code.

**Conclusion:** The "100% CONNECTED" integration layer is **non-functional**. It is the single largest discrepancy between docs and reality.

### 3.5 Database & Migrations (`backend/alembic`, `app/db`)

- 10 ORM models; 6 tables created by initial migration (`users`, `organizations`, `projects`, `missions`, `memberships`, `simulation_runs`), 3 by comms migration (`comm_scenarios`, `link_configs`, `comms_simulation_runs`), 1 by audit migration (`audit_logs`). Table coverage looks complete for the models.
- **P0 broken revision chain** (see 3.1). Until fixed, no environment can migrate from scratch.
- `app/db/seed.py` exists (9 inserts) — minimal demo data; needs expansion for a working demo.
- TimescaleDB schema (`timescaledb/`) defines hypertables but is only used by the un-wired integration bridge.

### 3.6 Infrastructure — ⚙️ / ❌

- **k8s/** (8 manifests): namespace, configmap, deployment, service, ingress, hpa, postgres statefulset. **P2:** deployment uses `image: aurora-backend:latest` / `aurora-frontend:latest` with **no registry prefix** and `imagePullPolicy: Always` → will fail `ImagePullBackOff` in any real cluster. Only backend/frontend/postgres are covered; no manifests for Redis, Celery, microservices, Kafka, etc. (those live only in Helm/compose).
- **helm/aurora-nav/** (16 files): templates for backend, microservices, MLOps (Triton, Feast), TimescaleDB, Istio gateway, secrets, HPA; dev/staging/prod values. More complete than k8s/ but references images/components (Triton, Feast, microservices) that are themselves stubs or absent.
- **terraform/aws/** (490 LOC): `main.tf`, `variables.tf`, EKS module, tfvars example — looks like a reasonable starting point.
- **terraform/gcp/** and **terraform/azure/**: **completely empty** (only an empty `modules/` directory, 0 files) despite `CLOUD_DEPLOYMENT.md` presenting AWS/GCP/Azure as available. ❌
- **istio/, kong/, kafka/, flink/, mlops/, data-lake/, enterprise/, apis/, timescaledb/**: configuration/manifests with little-to-no runtime linkage to the running monolith. Treat as ⚙️ scaffolding.

### 3.7 CI/CD (`.github/workflows`, `argocd/`)

- `ci.yml`: ruff lint, mypy, pytest+coverage, Codecov; frontend ESLint, tsc, build; Docker buildx for backend+frontend; Trivy scan → CodeQL SARIF. Reasonable structure.
- `deploy.yml`, `release.yml`, `cd-microservices.yml`: present. Release uses semantic-release (`.releaserc.json`).
- **Risks:** pytest will fail until the migration chain is fixed and DB fixtures work; `npm run lint`/`tsc --noEmit` will likely surface the type issues from the auth contract mismatch; CD targets clusters/images that are not yet deployable.
- `argocd/application.yaml` + `project.yaml`: GitOps definitions present; depend on Helm chart correctness above.

### 3.8 Scripts (`scripts/`, root `*.sh`)

- `setup.sh`, `start-integrated.sh`, `k8s-deploy.sh`, plus `scripts/`: `deploy-production.sh`, `deploy-kubeflow.sh`, `backup-database.sh`, `restore-database.sh`, `migrate-data.sh`, `load-test.sh`, `setup-cdn.sh`, `setup-monitoring-alerts.sh`, `train-ml-models.py`.
- These assume the integrated stack works; several will fail because they orchestrate the un-wired microservices / empty Terraform / un-pinned images.

### 3.9 Monitoring (`monitoring/`)

- `prometheus.yml`, `alerts.yml`, `alertmanager.yml`, `docker-compose.monitoring.yml` present. **Gap:** backend has no confirmed `/metrics` Prometheus exporter endpoint wired into `main.py`; alerts target services that may not expose metrics.

### 3.10 Documentation (34 `.md`)

- Extensive: `README.md`, `DEEP_PLATFORM_ANALYSIS.md`, `PLATFORM_ANALYSIS.md`, `REALITY_CHECK.md`, `IMPLEMENTATION_STATUS.md`, `ENTERPRISE_SCALING_ROADMAP.md`, `CI_CD.md`, `CLOUD_DEPLOYMENT.md`, `K8S_DEPLOYMENT.md`, etc.
- **P3:** README/FINAL_ACHIEVEMENT_SUMMARY assert "100% integration," "fully connected," "15/15 complete," "production-ready SaaS." These are contradicted by findings in 3.3-3.6. Interestingly, `REALITY_CHECK.md` and `DEEP_PLATFORM_ANALYSIS.md` appear more candid — there is internal inconsistency across docs.

---

## 4. Gap Analysis (by Severity)

### P0 — Blocks basic operation (must fix first)

| # | Gap | Location | Impact |
|---|---|---|---|
| P0-1 | Alembic revision chain broken (`down_revision` uses filename not revision id) | `backend/alembic/versions/20250117_add_communications_models.py` | Cannot create DB from scratch; CI tests + fresh deploys fail |
| P0-2 | Frontend login reads non-existent `response.user` | `frontend/src/lib/auth-context.tsx` | Login appears to succeed but user state is undefined |
| P0-3 | Frontend signup expects tokens; backend returns user only | `auth-context.tsx` vs `backend/app/api/auth.py` | Signup never logs user in |
| P0-4 | `/auth/me` called as POST; backend is GET | `auth-context.tsx` | 405 on user reload |
| P0-5 | ~20 `SIMULATION_API` URL mismatches frontend↔backend | `frontend/src/lib/api-config.ts` | Most simulation pages 404 on submit |
| P0-6 | `torch` imported but not declared dependency | `backend/app/ml/*` + `pyproject.toml` | ML import errors in clean env |

### P1 — Core feature broken/missing

| # | Gap | Location | Impact |
|---|---|---|---|
| P1-1 | Integration layer never imported/wired | `integration/*` | No events, no streaming, no service routing |
| P1-2 | Hardcoded `localhost:5002` in org pages | `orgs/[orgId]/projects`, `orgs/[orgId]/dashboard` | Projects/dashboard never load |
| P1-3 | `/organizations/{id}/dashboard` endpoint missing | backend | Dashboard page broken even with correct host |
| P1-4 | WebSocket backend never consumed by UI | `frontend/*` | No live telemetry/streaming UX |
| P1-5 | TAN/USBL/IMU-characterization routes missing | `backend/app/api/simulations.py` | UI features unreachable |
| P1-6 | LPI/Doppler/Routing comms routes missing | `backend/app/api/communications.py` | UI features unreachable |
| P1-7 | 5 frontend pages have no API calls (mock only) | comms/lpi, comms/doppler, comms/routing, nav/tan, nav/usbl | Fake functionality |
| P1-8 | No Prometheus `/metrics` exporter in backend | `backend/app/main.py` | Monitoring stack has nothing to scrape |
| P1-9 | Seed data minimal | `backend/app/db/seed.py` | No working demo out of the box |

### P2 — Enterprise / scaling gaps

| # | Gap | Location |
|---|---|---|
| P2-1 | Microservice navigation/acoustic logic is placeholder (centroid, hardcoded GDOP) | `services/navigation-service/app/services/navigation.py` |
| P2-2 | No tests for any microservice | `services/*` |
| P2-3 | No tests for integration layer | `integration/*` |
| P2-4 | k8s images unpinned `:latest`, no registry, Always pull | `k8s/deployment.yaml` |
| P2-5 | GCP + Azure Terraform empty | `terraform/gcp`, `terraform/azure` |
| P2-6 | k8s manifests miss Redis/Celery/microservices | `k8s/` |
| P2-7 | Helm references stub MLOps (Triton/Feast) | `helm/aurora-nav/templates/mlops-*` |
| P2-8 | Kafka/Istio/Kong/Flink configs not runtime-linked | `kafka/`, `istio/`, `kong/`, `flink/` |
| P2-9 | No e2e tests (Playwright/Cypress) | repo-wide |
| P2-10 | Secrets management not production-grade | `helm/.../secrets.yaml` |
| P2-11 | CD pipelines target undeployable artifacts | `.github/workflows/cd-*`, `deploy.yml` |
| P2-12 | TimescaleDB bridge handles only IMU sensor type | `integration/bridges/timescale_writer.py` |

### P3 — Polish / docs

| # | Gap |
|---|---|
| P3-1 | README/achievement docs overstate completeness ("100% connected") |
| P3-2 | Internal doc inconsistency (REALITY_CHECK vs README) |
| P3-3 | No CHANGELOG tied to release automation reality |
| P3-4 | Sim modules contain leftover TODO/placeholder markers |
| P3-5 | `celerybeat-schedule` binary committed to repo |
| P3-6 | No API contract/OpenAPI snapshot test to prevent future drift |
| P3-7 | No architecture decision record on monolith-vs-microservices direction |
| P3-8 | Monitoring alerts not validated end-to-end |

---

## 5. Integration Point Map

| From → To | Mechanism | Status |
|---|---|---|
| Frontend → Backend (auth) | REST + JWT | 🔗 Broken (response shape + HTTP verb mismatch) |
| Frontend → Backend (simulations) | REST | 🔗 Broken (~20 URL mismatches) |
| Frontend → Backend (orgs/projects/dashboard) | REST | 🔗 Broken (wrong host :5002 + missing endpoint) |
| Frontend → Backend (live updates) | WebSocket | ❌ Not implemented in UI |
| Backend → Microservices | HTTP via `ServiceBridge` | ❌ Never wired |
| Backend → Kafka | `EventPublisher` | ❌ Never wired (dep missing) |
| Backend → TimescaleDB | `TimescaleIntegration` | ❌ Never wired (IMU-only) |
| Microservices → Kafka | `shared/utils/kafka_bus` | ⚙️ Code exists, no consumer |
| Backend → Redis (cache/celery) | redis-py / Celery | ✅ Working |
| Backend → Postgres | SQLAlchemy + Alembic | 🔗 Working code, broken migration chain |
| CI → Registry → k8s/Argo | GitHub Actions → Helm/Argo | ⚙️ Defined, artifacts not deployable |
| Prometheus → Backend metrics | scrape `/metrics` | ❌ No exporter endpoint |

---

## 6. Detailed Implementation Plan (Phased)

> Effort estimates assume one experienced full-stack engineer; parallelizable where noted. "d" = engineer-day (~6 focused hours).

### PHASE 0 — Critical Fixes (make what exists actually work) — ~7-8 days

**Goal:** A developer can `docker-compose up`, run migrations, sign up, log in, and run every simulation page successfully against the monolith.

| Task | Files | Effort | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 0.1 Fix Alembic chain | `backend/alembic/versions/20250117_add_communications_models.py` (set `down_revision = '001_initial'`) | 0.5d | — | `alembic upgrade head` succeeds on empty DB; `alembic downgrade base` works |
| 0.2 Fix login contract | `auth-context.tsx` (do not read `response.user`; after token set, GET `/auth/me`) | 0.5d | — | Login sets real user; refresh persists session |
| 0.3 Fix signup flow | `auth-context.tsx` + optionally backend `signup` to also issue tokens | 0.5d | — | Signup logs user in or redirects to login cleanly |
| 0.4 Fix `/auth/me` verb | `auth-context.tsx` use `apiGet` | 0.25d | 0.2 | `/auth/me` returns 200 |
| 0.5 Align all SIMULATION_API URLs | `frontend/src/lib/api-config.ts` (+ per-page payloads) | 2d | — | Every nav/comms/ml page returns 200 and renders a chart |
| 0.6 Add missing sim routes (tan, usbl, imu-characterization) | `backend/app/api/simulations.py` (wrap existing `tan.py`,`usbl.py`,`imu.py`) | 1.5d | 0.5 | New routes return valid results; covered by tests |
| 0.7 Add missing comms routes (lpi, doppler, routing) or remove UI claims | `backend/app/api/communications.py` (wrap `lpi_waveforms.py`,`network_routing.py`) | 1.5d | 0.5 | Routes return results; pages wired |
| 0.8 Declare torch (or remove torch paths) | `backend/pyproject.toml` | 0.25d | — | Clean venv install + import succeeds |
| 0.9 Fix hardcoded `:5002` host | `orgs/[orgId]/projects/page.tsx`, `orgs/[orgId]/dashboard/page.tsx` | 0.25d | — | Pages use `API_BASE_URL`; load data |

**Testing requirements (Phase 0):** Add `backend/tests/test_sim_routes.py` covering tan/usbl/imu/lpi/doppler/routing routes; add a frontend contract test asserting every `SIMULATION_API` URL matches a backend route (snapshot of `/openapi.json`). CI must pass `alembic upgrade head` in a Postgres service container.

### PHASE 1 — Core Features (essential for MVP) — ~9-10 days

**Goal:** Full single-tenant MVP: orgs/projects/missions CRUD, run + persist simulations, live updates, seeded demo.

| Task | Files | Effort | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1.1 Implement org dashboard endpoint | `backend/app/api/organizations.py` (`GET /organizations/{id}/dashboard`) | 1d | 0.9 | Dashboard page renders real aggregates |
| 1.2 Wire the 5 mock-only pages to real APIs | comms/lpi, comms/doppler, comms/routing, nav/tan, nav/usbl | 2d | 0.6, 0.7 | Pages call backend; no client-side fabrication |
| 1.3 Implement WebSocket consumer in UI | new `frontend/src/lib/ws-client.ts` + mission/sim pages | 2.5d | — | Live telemetry stream visible during a running sim |
| 1.4 Persist simulation runs end-to-end | `backend/app/api/simulation_runs.py`, models | 1.5d | 0.5 | Runs stored, listable, re-openable with results |
| 1.5 Expand seed data + demo script | `backend/app/db/seed.py`, `setup.sh` | 1d | 0.1 | `make seed` produces a demo org/project/mission with sample runs |
| 1.6 Backend Prometheus `/metrics` | `backend/app/main.py` (prometheus-fastapi-instrumentator) | 0.5d | — | `/metrics` scrapeable; appears in Prometheus targets |
| 1.7 Review/finish sim TODO placeholders | `app/sim/export.py`, `runner.py`, `monte_carlo.py`, comms modules | 1.5d | — | No TODO/placeholder in shipped paths; covered by tests |

**Testing (Phase 1):** API integration tests for dashboard + simulation_runs persistence; WebSocket integration test; frontend page tests for the 5 newly-wired pages; coverage target ≥75% backend.

### PHASE 2 — Integration (connect or cut) — ~12-15 days

**Decision gate:** Choose ONE direction. The microservices currently add risk without value because the monolith already implements better logic.

**Option A (recommended): Consolidate to modular monolith.** Delete `services/`, `integration/`, and microservice compose; keep monolith + Redis/Celery + (optionally) TimescaleDB streaming wired *inside* the monolith. Update docs to match. (~5-6d, mostly deletion + doc correction + wiring TimescaleDB writer into the sim runner with all sensor types, not just IMU.)

**Option B: Actually build the distributed system.** Then:

| Task | Files | Effort | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 2.1 Wire `EventPublisher` into backend | `backend/app/main.py` startup + `app/api/*` after writes; add `confluent-kafka` dep | 2d | — | Domain events visible in Kafka UI on CRUD/sim events |
| 2.2 Wire `ServiceBridge` with fallback | `backend/app/main.py` + selected routes | 2d | — | Requests routed to microservice, fall back to local on failure |
| 2.3 Wire `TimescaleIntegration` for all sensor types | `integration/bridges/timescale_writer.py` + sim runner | 2d | — | IMU/DVL/depth/etc. rows land in TimescaleDB during a run |
| 2.4 Replace stub nav logic with real algorithms | `services/navigation-service/app/services/navigation.py` (port EKF/USBL/LBL from monolith into a shared lib) | 3d | — | Microservice output matches monolith within tolerance |
| 2.5 Add microservice + integration tests | `services/*/tests`, `integration/tests` | 3d | 2.1-2.4 | ≥70% coverage on services; event round-trip test |
| 2.6 API gateway routing (Kong/Istio) live | `kong/`, `istio/` | 2d | 2.2 | Gateway routes external traffic to services with mTLS |

**Testing (Phase 2):** event round-trip tests (publish→consume→DB), service contract tests, TimescaleDB write/read verification, gateway smoke tests.

### PHASE 3 — Enterprise Features — ~15-20 days

| Task | Files | Effort | Acceptance criteria |
|---|---|---|---|
| 3.1 Real MLOps serving (Triton/Feast or simpler) | `mlops/`, `helm/.../mlops-*` | 4d | Model served behind API; feature store populated; `train-ml-models.py` produces a registered model |
| 3.2 Flink streaming jobs operational | `flink/` | 3d | A real job consumes Kafka, writes derived metrics |
| 3.3 Data lake (MinIO/Iceberg) ingestion | `data-lake/` | 3d | Sim outputs land in object storage with table catalog |
| 3.4 Multi-tenant RBAC hardening | `backend/app/core/permissions.py`, memberships | 3d | Cross-org isolation enforced + tested |
| 3.5 Audit/compliance reporting | `backend/app/api/audit.py` | 2d | Exportable audit trail; retention policy |
| 3.6 Advanced comms (system designer end-to-end) | `app/sim/comms/system_designer.py` + UI | 3d | Full link design workflow from UI |

### PHASE 4 — Production Readiness — ~10-13 days

| Task | Files | Effort | Acceptance criteria |
|---|---|---|---|
| 4.1 Pin/registry images, fix pull policy | `k8s/deployment.yaml`, helm values | 1d | Images `registry/aurora-*:<sha>`; cluster pulls successfully |
| 4.2 Complete k8s for all components | `k8s/` (Redis, Celery, services, ingress TLS) | 2d | Full stack deploys to a kind/minikube cluster |
| 4.3 Complete GCP + Azure Terraform | `terraform/gcp/*`, `terraform/azure/*` | 4d | `terraform plan` succeeds for all 3 clouds; parity with AWS module |
| 4.4 Secrets management (sealed-secrets/Vault/SOPS) | `helm/.../secrets.yaml`, CI | 1.5d | No plaintext secrets in repo; CI injects at deploy |
| 4.5 Wire monitoring end-to-end + validate alerts | `monitoring/*`, dashboards | 1.5d | Prometheus scrapes app+services; alerts fire in test |
| 4.6 Load + soak testing | `scripts/load-test.sh` | 1.5d | Documented throughput/latency SLOs met |
| 4.7 Security: SAST/DAST gates, dependency pinning, CSP | CI, frontend headers | 1.5d | Trivy/CodeQL clean of highs; CSP + auth hardening |
| 4.8 Correct all documentation | `README.md`, `*ACHIEVEMENT*`, `IMPLEMENTATION_STATUS.md` | 1d | Docs match reality; remove false "100%" claims |

---

## 7. Resource Requirements

**Total estimated effort to "fully functioning, production-deployable":**

| Phase | Option A (monolith) | Option B (distributed) |
|---|---|---|
| Phase 0 | 7-8 d | 7-8 d |
| Phase 1 | 9-10 d | 9-10 d |
| Phase 2 | 5-6 d | 12-15 d |
| Phase 3 | 15-20 d | 15-20 d |
| Phase 4 | 10-13 d | 12-15 d |
| **Total** | **~46-57 d (9-12 wks, 1 eng)** | **~55-68 d (11-14 wks, 1 eng)** |

**Recommended team:** 1 backend (Python/FastAPI), 1 frontend (Next.js/TS), 1 DevOps/SRE (k8s/Terraform). With this team, Phases 0-2 (a genuinely working, deployable MVP) land in **~4-5 calendar weeks**.

**Tooling/infra:** Postgres + Redis (dev), a container registry (GHCR/ECR), one managed k8s cluster (EKS) for staging, GitHub Actions minutes, optional managed Kafka if pursuing Option B.

**Recommendation:** Pursue **Option A** unless there is a concrete scaling requirement (>thousands of concurrent simulations) that justifies the distributed complexity. The monolith is already the high-quality artifact; the microservices are net technical debt today.

---

## 8. Success Metrics

**Phase 0 done when:**
- `alembic upgrade head` succeeds on a clean DB in CI.
- 100% of frontend `SIMULATION_API` URLs resolve to a live backend route (enforced by an OpenAPI contract test).
- Sign up → log in → run any simulation page → see a chart, with zero console/network errors.

**Phase 1 done when:**
- Org → Project → Mission → run simulation → persisted run visible, all via UI.
- Live telemetry visible over WebSocket during a run.
- `/metrics` scraped by Prometheus; backend test coverage ≥75%.

**Phase 2 done when (Option A):** `services/`+`integration/` removed or fully wired; TimescaleDB streaming works for all sensor types with tests; docs corrected. **(Option B):** event round-trip + service routing + gateway all green in integration tests.

**Phase 3/4 done when:** Full stack deploys to staging k8s from a tagged release via Argo; Terraform `plan` clean for AWS/GCP/Azure; alerts fire under fault injection; load test meets documented SLOs; no high-severity SAST/DAST findings.

**Platform-wide definition of "fully functioning":**
- Zero broken frontend→backend links (contract test enforced in CI).
- Every documented feature is reachable and backed by real computation (no mock-only pages).
- Backend ≥80%, frontend ≥70% coverage; at least one e2e happy-path test.
- One-command local bring-up and one-command staging deploy both succeed from a clean checkout.

---

## 9. Appendix: File-Level Findings

### A. Confirmed broken specifics

- `backend/alembic/versions/20250117_add_communications_models.py:14` — `down_revision = '20250117_initial_migration'` should be `'001_initial'`.
- `frontend/src/lib/auth-context.tsx:52` — `apiPost(API_ENDPOINTS.AUTH.ME, {})` should be `apiGet`.
- `frontend/src/lib/auth-context.tsx:76,94` — `setUser(response.user)` where `response` has no `user`.
- `frontend/src/lib/api-config.ts:57,61,58,59,62` — `ekf-fusion`/`allan-variance`/`tan`/`usbl`/`imu-characterization` mismatched or missing backend routes.
- `frontend/src/lib/api-config.ts:65-80` — comms + ML URLs mismatched vs backend (`/modulation/simulate`, `/ofdm/simulate`, `/mac/simulate`, `/coding/compare-ber`, `/spectrum/sense`, `/relay-buoy/simulate`, `/channel/underwater/...`).
- `frontend/src/app/orgs/[orgId]/projects/page.tsx:62,90` and `frontend/src/app/orgs/[orgId]/dashboard/page.tsx:97,98` — hardcoded `http://localhost:5002` + nonexistent `/dashboard` endpoint.
- `integration/adapters/service_bridge.py`, `integration/middleware/kafka_publisher.py`, `integration/bridges/timescale_writer.py` — defined but never imported; wiring only in comments.
- `services/navigation-service/app/services/navigation.py:105,108` — beacon centroid + hardcoded `gdop=2.5` "Placeholder".
- `backend/app/ml/__init__.py:29-31` — imports `torch` not declared in `backend/pyproject.toml`.
- `terraform/gcp/`, `terraform/azure/` — 0 files (empty `modules/`).
- `k8s/deployment.yaml:27,105,156` — unpinned `:latest` images, no registry, `imagePullPolicy: Always`.

### B. Backend route inventory (for contract alignment)

- **simulations:** `/run/ins-drift`, `/run/dvl-aiding`, `/run/lbl-positioning`, `/run/full-fusion`, `/demos/available`, `/run/monte-carlo`, `/analyze/allan-variance`, `/export/{format}`, `/multi-auv/simulate`, `/mission-planning/generate`, `/environment/report`, `/ins-drift`, `/dvl-aiding`, `/lbl-positioning`.
- **communications:** `/modulations`, `/modulations/{type}/constellation|ber-curve|eye-diagram`, `/channel/underwater/characteristics|attenuation`, `/link-budget/{domain}`, `/link-budget/defaults/{domain}`, `/coding/schemes|compare-ber`, `/scenarios` CRUD, `/demos/*`, `/ofdm/info|simulate`, `/mac/protocols|simulate|compare`, `/spectrum/sense`, `/relay-buoy/latency-breakdown|simulate`, `/modulation/simulate`, `/demos/phase5`.
- **ml** (prefix `/ml`): `/channel/predict`, `/ins/correct`, `/anomaly/detect`, `/channel/train`, `/ins/train`, `/anomaly/train`, `/training/{task_id}/status`, `/models/status`, `/demo`.

### C. Asset inventory

- Backend Python: ~27.7k LOC; Services: ~2.9k LOC; Integration: 226 LOC; Frontend TS/TSX: ~12.5k LOC.
- Tests: backend 5 files / 113 test fns; frontend 3 test files; services 0; integration 0.
- Docs: 34 markdown files (some internally contradictory on completeness).

### D. Recommended immediate next 5 actions

1. Fix the Alembic `down_revision` (P0-1) — one-line change unblocks all DB setup and CI.
2. Add an OpenAPI-vs-`SIMULATION_API` contract test, then fix every URL (P0-5) — stops silent 404 drift forever.
3. Repair the auth context (P0-2/3/4) — unblocks the entire authenticated UX.
4. Decide Option A vs B for the integration layer (Phase 2 gate) — stops investing in dead scaffolding.
5. Correct the README "100%/fully connected" claims (P3-1) — restores trust in the documentation.

---

*End of report.*
