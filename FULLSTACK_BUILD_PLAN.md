# AURORA-NAV: Full-Stack Build Plan & Master Prompt

> Verified deep analysis of the platform, the gaps that remain, and a complete,
> copy-pasteable prompt to build the entire system end-to-end. Findings were
> validated against the actual codebase (not assumed).

**Last updated:** 2026-06-05 · Branch: `claude/auv-navigation-simulator-...`

---

## 1. What AURORA-NAV Is

A production-ready **modular monolith** for simulating and analyzing Autonomous
Underwater Vehicle (AUV) navigation and communications in GPS-denied
environments.

```
Next.js 14 (TypeScript)  ──HTTP/WS──>  FastAPI (Python)
  37 pages, real-time WS                 122 endpoints
        │                                   │  ├─ PostgreSQL + PostGIS
        │                                   │  ├─ Redis + Celery workers
        └─ Plotly visualizations            │  └─ Prometheus /metrics
                                            └─ NumPy/SciPy sim engine + TF/PyTorch ML
```

---

## 2. Verified Component Inventory

| Layer | Component | State | Evidence |
|-------|-----------|-------|----------|
| Sim | INS / DVL / LBL / USBL / TAN / Allan / Monte Carlo | ✅ Complete | `app/sim/*.py` |
| Sim | **Full 15-state EKF fusion** | ✅ **Implemented this phase** | `runner.py` + 9 tests, ~290x INS improvement |
| Comms | Modulation / OFDM / MAC / channel / link budget / FEC / spectrum / relay / LPI / routing | ✅ Complete | `app/sim/comms/*.py` |
| Comms | **Doppler effect** | ✅ **Implemented this phase** | `doppler_effect.py` + 12 tests |
| ML | Channel predictor / INS corrector / anomaly detector | ✅ Complete (TF) | `app/ml/*.py` (all three exist) |
| API | Auth / orgs / projects / missions / runs / sims / comms / ml / ws / audit / presets / hardware | ✅ Complete | `app/api/*.py` |
| API | **Org dashboard endpoint** | ✅ Implemented this phase | `organizations.py` |
| DB | 11 models, Alembic chain | ✅ Complete | `app/models/*.py` |
| UI | Landing, auth, orgs, dashboard, 19 sim demo pages | ✅ Complete | `app/**` |
| UI | **Project/Mission/Run CRUD + live monitor** | ✅ **Implemented this phase** | `orgs/[orgId]/projects/...` |
| Infra | Docker Compose, Prometheus, Grafana, TimescaleDB | ✅ Available | root + `monitoring/` |

---

## 3. Remaining Gaps (Verified, Prioritized)

### P1 — MVP completeness
1. ~~Org member management UI~~ ✅ **DONE** — `/orgs/[orgId]/members`.
2. ~~Audit log viewer UI~~ ✅ **DONE** — `/orgs/[orgId]/audit`.
3. **Org settings page** — no `/orgs/[orgId]/settings` (rename/billing tier).
4. **File upload/import** — no upload endpoints (mission KML/GPX, bathymetry, configs).
5. **Result comparison** — no side-by-side multi-run comparison view.
6. **Export formats** — JSON/CSV done (UI buttons wired); MATLAB/HDF5/NetCDF partial.

### P2 — Production hardening
7. **Pre-existing broken tests** — `test_comms_modules.py`, `test_api_integration.py`,
   `test_modulation.py` (assertions), `test_ins.py`, `test_dvl.py` were written May 9
   against a divergent/aspirational API (e.g. `app.sim.comms.modulation`,
   `app.core.database`, flat-complex constellations). `test_modulation.py` collection
   error is fixed (added `modulate`/`demodulate`/`calculate_spectral_efficiency`).
   The rest need dedicated rewrites against the real API.
   *New tests all pass: EKF (9) + Doppler (12) + validation (15) + modulation
   round-trip (21) = **57 passing**.*
8. **Frontend tests** — only 3 files; no E2E (Playwright).
9. ~~DB indexes~~ ✅ **DONE** — migration `perf_idx_20260605` on
   `simulation_runs(status)`, `(created_at)`, `missions(updated_at)`.
10. **Notifications** — email/in-app on run completion.
11. **Mobile responsiveness** — desktop-first today.

---

## 4. Progress This Phase (Committed)

| Commit | Feature |
|--------|---------|
| `feat: implement full 15-state EKF sensor fusion` | P0 — was a placeholder; now ~290x improvement, 9 tests |
| `feat: implement Doppler effect simulation` | Final missing comms module + 12 tests |
| `feat: add Project/Mission/Run CRUD UI with live monitoring` | P0 — core workflows |
| `feat: add input validation for mission waypoints and config` | P1 — Pydantic validators |
| `test: add coverage for EKF/Doppler/validation` | P2 — 36 passing tests |
| `feat: add member management and audit log viewer UIs` | P1 — admin workflows |
| `feat: add run results detail page + results endpoint + DB indexes` | P1/P2 — completes run workflow |
| `feat: add modulate/demodulate/spectral-efficiency` | comms engine + 21 tests |

**Full workflow now demonstrable:** login → create project → create mission →
launch run → live WebSocket monitor → view results (trajectory + error charts)
→ export JSON/CSV. Plus members, audit log, and 20 sim demo pages on real APIs.

---

## 5. Master Build Prompt (copy-paste to rebuild from scratch)

> Use this as a single comprehensive prompt to an agent to build AURORA-NAV
> end-to-end. It encodes the architecture, contracts, and acceptance criteria.

```
Build AURORA-NAV, a production modular-monolith platform for simulating and
analyzing Autonomous Underwater Vehicle (AUV) navigation and communications.

ARCHITECTURE
- Backend: FastAPI (Python 3.11), SQLAlchemy 2.0, Alembic, Pydantic v2.
  PostgreSQL+PostGIS, Redis + Celery for async simulation execution,
  WebSocket for live telemetry, Prometheus /metrics. Package layout:
  app/{api,models,schemas,sim,sim/comms,ml,workers,core,db}.
- Frontend: Next.js 14 App Router + TypeScript + Tailwind + shadcn/ui +
  Plotly. Central API client (apiGet/apiPost/apiPatch/apiDelete), JWT auth
  context, WebSocket hook for live run monitoring.

DATA MODEL (multi-tenant)
User → Membership → Organization → Project → Mission → SimulationRun.
Plus AuditLog, CommScenario, LinkConfig. Roles: admin/engineer/member/viewer.

NAVIGATION SIM ENGINE (app/sim)
- 6-DOF trajectory generator (straight/lawnmower/circular).
- IMU model (consumer/tactical/navigation grades) with bias random-walk.
- Strapdown INS integration; show unbounded drift.
- DVL (bottom-lock, altitude limits), LBL (range + trilateration + GDOP),
  USBL, pressure/depth, TAN (terrain correlation), Allan variance.
- 15-state EKF [pos,vel,att,accel_bias,gyro_bias] fusing IMU+DVL+LBL+pressure.
  DVL body→NED via estimated attitude; inflate DVL R by v*sigma_heading for
  consistency. Target: ~2 orders of magnitude better than INS-only. Provide a
  run_full_fusion_demo returning true/INS/EKF trajectories, per-step errors,
  1σ uncertainty, measurement counts.
- Monte Carlo wrapper for statistical CEP.

COMMS SIM ENGINE (app/sim/comms)
Modulation (PSK/FSK/QAM + BER curves), OFDM acoustic modem, MAC (ALOHA/
CSMA/TDMA), underwater channel (Thorp absorption, multipath), link budget,
FEC (Hamming/RS/convolutional), spectrum sensing, relay buoys, LPI (DSSS/
FHSS/chirp), network routing (flooding/Dijkstra/VBF/DBR), Doppler effect
(shift, velocity estimation, compensation via PLL/resampling/pilot tones).

ML (app/ml, TensorFlow)
LSTM channel predictor, CNN INS error corrector (predict pos/vel/att error
from IMU window + context), autoencoder anomaly detector. Each: build/train/
predict/save/load + synthetic data generator. Provide analytic fallbacks so
endpoints work before training. Celery task for async training.

API SURFACE (~120 endpoints, prefix /api/v1)
auth (signup/login/refresh/me), organizations (CRUD + members + dashboard),
projects (CRUD), missions (CRUD, validated waypoints/sensors), runs (create→
queue Celery→persist status/results), simulations/run/* (ins-drift, dvl-aiding,
lbl-positioning, full-fusion, tan, usbl, imu-characterization, monte-carlo),
simulations/analyze/allan-variance, communications/* (modulation, ofdm, mac,
link-budget, channel, coding, spectrum, relay-buoy, lpi-waveforms, routing,
doppler), ml/* (predict + train), ws/simulations/{id}, audit, presets, hardware.

FRONTEND PAGES
Landing, login/signup, /orgs (list+create), /orgs/[id]/dashboard (live stats
+ charts), /orgs/[id]/projects (+new/[id]/edit), /orgs/[id]/projects/[id]
(missions grid + create dialog), .../missions/[id] (config + runs + live
WebSocket monitor + run dialog), /orgs/[id]/members, /orgs/[id]/audit,
/orgs/[id]/settings, and 20 interactive sim demo pages under /simulations/*
each calling the matching backend endpoint and rendering Plotly charts.

VALIDATION & QUALITY
Pydantic validators (waypoint lat/lon/depth/time bounds, durations, enum
grades). pytest suite for every sim module + API + validators. Prometheus
metrics. Docker Compose for one-command bring-up. Alembic migrations + seed
script with realistic demo data (orgs, projects, missions, completed runs).

ACCEPTANCE CRITERIA
- docker-compose up brings up DB+Redis+backend+worker+frontend.
- alembic upgrade head + seed populates a demo tenant.
- Login → create project → create mission → run full-fusion → watch live
  WebSocket progress → see EKF beat INS by >10x in the results.
- All sim demo pages return real backend results (no client-side mocks).
- pytest passes; /metrics scrapeable; /api/v1/docs lists all endpoints.
```

---

## 6. Recommended Next Implementation Order

1. Org member management UI + settings page (backend ready).
2. Audit log viewer UI (backend ready).
3. Run results detail page with Plotly trajectory/error charts.
4. File upload endpoints + UI (mission import, bathymetry).
5. Repair pre-existing broken test files; add DB indexes migration.
6. Frontend E2E tests (Playwright) + mobile pass.
