# AURORA-NAV Master Prompt — Full Analysis, Gap Report & Complete Build Specification

> This document is two things at once:
> 1. **The analysis** — a codebase-verified audit of the platform: what exists, what's broken, what's missing, and the prioritized plan to fix it.
> 2. **The prompt** — a complete, self-contained specification that can be handed to an engineering agent (or team) to build, finish, or rebuild the entire fullstack platform to a fully functional state.
>
> Every finding below was verified against the actual code, not assumed.

---

# PART 1 — THE ANALYSIS

## 1.1 Platform Identity

AURORA-NAV is a **production modular monolith** for simulating and analyzing Autonomous Underwater Vehicle (AUV) navigation and acoustic communications in GPS-denied environments.

```
Next.js 14 (TS, 40+ pages) ──HTTP/WS──> FastAPI (123 endpoints)
        │                                  ├─ PostgreSQL + PostGIS (11 models)
        │                                  ├─ Redis + Celery (async sim runs)
        └─ Plotly charts, WebSocket        ├─ Prometheus /metrics
           live telemetry                  └─ NumPy/SciPy sim engine + TensorFlow ML
```

## 1.2 Verified Component Inventory

| Layer | Component | Status |
|-------|-----------|--------|
| Navigation sim | INS, DVL, LBL, USBL, TAN, Allan variance, Monte Carlo | ✅ Complete |
| Navigation sim | **15-state EKF fusion** (IMU+DVL+LBL+pressure, ~290x vs INS-only) | ✅ Complete + 9 tests |
| Comms sim | Modulation (+mod/demod/spectral-eff), OFDM, MAC, channel, link budget, FEC, spectrum, relay, LPI, routing, **Doppler** | ✅ Complete + 33 tests |
| ML | LSTM channel predictor, CNN INS corrector, autoencoder anomaly detector | ✅ Complete (TF), analytic fallbacks |
| API | auth, orgs (+dashboard), projects, missions, runs (+results), sims, comms, ml, ws, audit, presets, hardware | ✅ Complete |
| DB | 11 models, Alembic chain (5 migrations incl. perf indexes), seed script | ✅ Complete |
| UI — demos | 20 interactive simulation pages, all on real APIs | ✅ Complete |
| UI — workflows | Auth, orgs, dashboard, projects CRUD, missions CRUD, run launch → **live WebSocket monitor** → results page (trajectory + error charts) → export | ✅ Complete |
| UI — admin | Members management, audit log viewer | ✅ Complete |
| Validation | Waypoint/duration/sensor-config Pydantic validators | ✅ Complete + 15 tests |
| Infra | Docker Compose, Prometheus /metrics, Grafana stack, TimescaleDB (optional) | ✅ Available |

## 1.3 Gaps & Issues (prioritized)

### P1 — Remaining functional gaps
| # | Gap | Evidence | Fix |
|---|-----|----------|-----|
| G1 | **Org settings page missing** | Backend `PATCH/DELETE /organizations/{id}` exist; no `/orgs/[id]/settings` page | Build settings page: rename, billing tier, danger-zone delete |
| G2 | **No file import** | Zero upload endpoints in `app/api/` | `POST /missions/{id}/waypoints/import` (JSON/CSV) + upload UI |
| G3 | **No run comparison** | Users can view one run at a time | Comparison page: metric table + overlaid error charts for 2+ runs |
| G4 | **Export formats partial** | JSON/CSV work; MATLAB/HDF5 stubs in `export.py` | Complete `.mat` via scipy.io, HDF5 via h5py (optional dep) |

### P2 — Quality & hardening
| # | Issue | Evidence | Fix |
|---|-------|----------|-----|
| Q1 | **Legacy test debt** | `test_dvl.py` (7 assertion failures), `test_modulation.py` (14 assertion mismatches), `test_comms_modules.py` + `test_api_integration.py` (import whole nonexistent modules) — all written 2025-05-09 against an aspirational API that was never built | Rewrite against the real API; delete tests for modules that don't exist |
| Q2 | No frontend E2E tests | 3 unit test files only | Playwright smoke: login → project → mission → run |
| Q3 | No notifications | — | Email/in-app on run completion (Celery hook exists) |
| Q4 | Desktop-first UI | — | Responsive pass on nav + tables |

### Non-issues (previously misreported, verified false)
- ~~"ML models missing"~~ — `ins_error_correction.py` and `anomaly_detection.py` are fully implemented.
- ~~"EKF placeholder"~~ — fixed; full fusion implemented and tested.
- ~~"Migration chain broken"~~ — fixed in Phase 0.
- ~~"20+ API URL mismatches"~~ — fixed in Phase 0.

---

# PART 2 — THE COMPLETE BUILD PROMPT

> Hand this section verbatim to an engineering agent to produce the entire platform.

```
You are building AURORA-NAV, a production-grade fullstack platform for
simulating and analyzing Autonomous Underwater Vehicle (AUV) navigation and
underwater acoustic communications. Build it as a modular monolith. Work
feature-by-feature; after each feature, verify it runs (execute the code,
run the tests) before moving on. Never leave placeholders — if a module is
listed here, implement it completely.

═══════════════════════════════════════════════════════════════════
STACK & LAYOUT
═══════════════════════════════════════════════════════════════════
Backend  : Python 3.11, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2,
           Celery + Redis, PostgreSQL + PostGIS, prometheus-client.
           Layout: backend/app/{api,models,schemas,sim,sim/comms,ml,
           workers,core,db}, backend/tests, backend/alembic.
Frontend : Next.js 14 App Router, TypeScript, Tailwind, shadcn/ui,
           Plotly (react-plotly.js), lucide-react icons.
           Layout: frontend/src/{app,components,components/ui,lib}.
Infra    : docker-compose.yml (postgres+postgis, redis, backend,
           celery-worker, frontend), monitoring/ (Prometheus+Grafana),
           optional timescaledb/.

═══════════════════════════════════════════════════════════════════
DATA MODEL (multi-tenant)
═══════════════════════════════════════════════════════════════════
User(email, hashed_password argon2, full_name, is_active, is_superadmin)
Membership(user_id, organization_id, role: admin|engineer|viewer)
Organization(name, slug, billing_tier)
Project(organization_id, name, description, created_by)
Mission(project_id, name, description, vehicle_model,
        environment_config JSON, sensor_config JSON, waypoints JSON,
        mission_duration_estimate_s)
SimulationRun(mission_id, simulation_type single|monte_carlo,
        status pending|running|completed|failed|cancelled,
        started_at, completed_at, parameters JSON, results_location,
        summary_metrics JSON, error_message)
AuditLog(user_id, organization_id, action enum, resource_type,
        resource_id, details/old_values/new_values JSON, ip, timestamp;
        composite indexes on (user,action),(org,timestamp),(resource))
CommScenario, LinkConfig, CommsSimulationRun (comms persistence).
Indexes: simulation_runs(status), simulation_runs(created_at),
        missions(updated_at).
Alembic migrations for everything + a seed script creating 3 users /
3 orgs / 6 projects / 12 missions / 3 completed runs with realistic
configs (REMUS-6000, Bluefin-21, sensor suites, waypoints).

═══════════════════════════════════════════════════════════════════
NAVIGATION SIMULATION ENGINE (backend/app/sim)
═══════════════════════════════════════════════════════════════════
utils.py    : euler_to_dcm (returns C_bn, body→NED), skew_symmetric.
motion.py   : VehicleState(time, position NED, velocity, attitude,
              angular_velocity); TrajectoryGenerator with straight_line,
              lawnmower_pattern, circular_path.
imu.py      : IMUConfig dataclass with consumer/tactical/navigation
              grade factories (noise density, bias walk, scale factor);
              IMUSimulator.measure(specific_force, angular_velocity) ->
              (accel_meas, gyro_meas) with evolving bias random walk.
ins.py      : StrapdownINS integration; simulate_ins_trajectory();
              compute_ins_errors() (final error, drift %). INS-only must
              show unbounded drift (hundreds of meters over ~1 km).
dvl.py      : DVLConfig (rate, noise, altitude limits, dropout);
              measure()/measure_ned() with bottom-lock validity;
              simulate_dvl_aided_trajectory reducing drift to <0.2%.
lbl.py      : Transponder arrays (square_array factory), range
              measurement with noise, position fix via least-squares
              trilateration, GDOP computation.
usbl.py     : Range+bearing positioning, error vs range.
pressure.py : Depth measurement with noise.
tan.py      : Terrain-aided navigation via bathymetry correlation.
allan_variance.py : IMU noise identification (ARW, bias instability).
ekf.py      : 15-state EKF [pos(3),vel(3),att(3),accel_bias(3),
              gyro_bias(3)]. predict() propagates state+covariance with
              linearized F; update_dvl/update_lbl/update_pressure use
              Joseph-form covariance updates; uncertainty accessors.
runner.py   : SimulationRunner with run_ins_drift_demo, run_dvl_aiding
              _demo, run_lbl_positioning_demo, and run_full_fusion_demo.
              FULL FUSION REQUIREMENTS (critical, easy to get wrong):
              - IMU predict every step; DVL every 2 steps (body→NED via
                the EKF's *estimated* attitude); pressure every 2 steps;
                LBL fix (ranges→trilateration) every 2 steps.
              - Inflate DVL measurement noise R by (v·σ_heading) to stay
                statistically consistent — transforming body-frame DVL
                through a drifting heading injects cross-track error the
                filter must not trust away.
              - Process noise: position≈0.5, velocity≈0.3 so absolute
                LBL fixes dominate steady state.
              - Acceptance: INS-only final error >50 m, EKF final <15 m,
                improvement >10x, stable across seeds (RMS <15 m).
              - Return true/INS/EKF trajectories, per-step horizontal
                errors, 1σ uncertainty, measurement counts, improvement.
monte_carlo.py : N-run batches, CEP50/CEP95 statistics.
export.py   : JSON, CSV, MATLAB (.mat), HDF5 exporters.

═══════════════════════════════════════════════════════════════════
COMMS SIMULATION ENGINE (backend/app/sim/comms)
═══════════════════════════════════════════════════════════════════
modulation_schemes.py : ModulationType enum (BPSK..QAM256);
    get_constellation_points -> ConstellationPoints dataclass;
    theoretical_ber_awgn; simulate_ber_curve; get_modulation_info;
    modulate(bits)->complex symbols; demodulate (nearest-point);
    calculate_spectral_efficiency(mod, code_rate).
ofdm.py, mac_protocols.py (ALOHA/CSMA/TDMA), underwater_channel.py
    (Thorp absorption, multipath, delay spread), link_budget.py,
    channel_coding.py (Hamming/RS/convolutional BER comparison),
    spectrum_sensing.py, relay_buoy.py, lpi_waveforms.py (DSSS/FHSS/
    chirp with processing gain + detection probability),
    network_routing.py (flooding/Dijkstra/VBF/DBR with topology,
    hop counts, energy, latency),
doppler_effect.py : calculate_doppler_shift(f,v,c=1500);
    generate_doppler_shifted_signal (cw/bpsk/fsk; tx/rx time series,
    spectra, FFT-based velocity estimation);
    simulate_doppler_compensation (frequency_tracking ≥90%, resampling
    ≥95%, pilot_tones ≥98% effectiveness); analyze_doppler_impact sweep.

═══════════════════════════════════════════════════════════════════
ML (backend/app/ml, TensorFlow; import-guard TF_AVAILABLE)
═══════════════════════════════════════════════════════════════════
BaseMLModel(train/predict/save/load/evaluate) + ModelMetadata.
UnderwaterChannelPredictor : LSTM seq→seq over [coherence_bw,
    delay_spread, doppler, path_loss, snr]; predict_next_channel_state
    returns physical units + link-adaptation recommendation.
INSErrorCorrectionModel : CNN over IMU window + context (depth,
    duration) → 9-dim error [pos,vel,att]; correct_ins_estimate
    subtracts predicted error; analytic physics fallback when untrained.
SensorAnomalyDetector : autoencoder over SensorReading(gyro, accel,
    dvl_velocity, altitude, bottom_lock, depth, pressure, ranges);
    is_anomaly via reconstruction-error threshold; severity levels.
Each has generate_synthetic_training_data(); Celery train task saves
versioned models under UPLOAD_DIR/models.

═══════════════════════════════════════════════════════════════════
API SURFACE (~123 endpoints, /api/v1, OpenAPI docs at /api/v1/docs)
═══════════════════════════════════════════════════════════════════
auth        : signup, login (JWT access+refresh), refresh, me, logout.
organizations: CRUD + GET /{id}/dashboard (project/mission/sim/member
              counts, recent audit activity, sims-by-type, 7-day daily
              counts) + members CRUD (admin-gated).
projects    : nested /organizations/{org}/projects CRUD with stats.
missions    : nested CRUD; Pydantic validators reject lat∉[-90,90],
              lon∉[-180,180], depth>11000 m, negative time, duration
              ≤0 or >30 days, imu_grade not in
              consumer|tactical|navigation.
              POST /{id}/waypoints/import — upload JSON or CSV file,
              validate every row, replace/append waypoints.
runs        : nested CRUD; create queues Celery task (single or
              monte-carlo), persists status/timestamps/summary_metrics/
              results_location; GET /{id}/status merges Celery progress;
              GET /{id}/results loads stored results JSON (graceful
              fallback to summary_metrics); POST /{id}/export queues
              json/csv/matlab/hdf5 export.
simulations : POST run/ins-drift, run/dvl-aiding, run/lbl-positioning,
              run/full-fusion, run/tan, run/usbl,
              run/imu-characterization, run/monte-carlo;
              POST analyze/allan-variance.
communications: modulation/simulate, ofdm/simulate, mac/simulate,
              link-budget/acoustic, channel/underwater/characteristics,
              coding/compare-ber, spectrum/sense, relay-buoy/simulate,
              lpi-waveforms, routing, doppler (simulate/compensation/
              impact-analysis via analysis_type param).
ml          : channel/predict, ins/correct, anomaly/detect + train
              endpoints (sync or Celery async).
websocket   : /ws/simulations/{run_id}?token=JWT — ConnectionManager
              keyed by run/org/user; ping/pong; get_status merges DB
              state + Celery progress; broadcast on completion.
audit       : org logs with action/resource/user/date filters
              (admin-gated), /actions list, /me/logs, /me/activity.
Infra endpoints: /health (db+redis+celery checks), /metrics (Prometheus
              counters/histograms/gauges), global exception handler,
              slowapi rate limiting, CORS, audit middleware.

═══════════════════════════════════════════════════════════════════
FRONTEND (frontend/src/app)
═══════════════════════════════════════════════════════════════════
lib/api-config.ts : API_BASE_URL from NEXT_PUBLIC_API_URL; API_ENDPOINTS
    + SIMULATION_API url maps (MUST match backend routes exactly);
    apiGet/apiPost/apiPut/apiPatch/apiDelete with Bearer injection;
    APIError + handleAPIError; setAuthToken/clearAuthToken/
    getAuthTokenValue.
lib/auth-context.tsx : login stores tokens then GETs /auth/me; signup
    creates user then logs in; user state + isAuthenticated.
lib/websocket.ts + use-simulation-websocket.ts : auto-reconnect
    (exponential backoff), 25 s ping, status/progress parsing, React
    hook with cleanup.
components/SimulationStatusMonitor.tsx : live status card with badge,
    progress bar, timestamps, connection dot, onComplete callback.

Pages:
  /            landing;  /login, /signup
  /orgs        list + create
  /orgs/[id]/dashboard   KPI cards, simulation-activity line chart,
                         type-distribution donut, recent activity,
                         quick actions; nav to Members/Audit/Projects
  /orgs/[id]/projects            grid + search + delete
  /orgs/[id]/projects/new        create form
  /orgs/[id]/projects/[pid]      detail: stats, missions grid,
                                 create-mission dialog (vehicle picker)
  /orgs/[id]/projects/[pid]/edit
  /orgs/[id]/projects/[pid]/missions/[mid]
        config cards, runs list, launch dialog (ins_drift|dvl_aiding|
        lbl_positioning|full_fusion), live WebSocket monitor,
        waypoint file import, "View Results" per run
  /orgs/[id]/projects/[pid]/missions/[mid]/runs/[rid]
        summary metric cards, Plotly trajectory comparison (true vs
        INS vs EKF, N-E plane, equal axis scale), error-over-time
        chart, JSON/CSV export buttons
  /orgs/[id]/projects/[pid]/missions/[mid]/compare?runs=1,2
        side-by-side metrics table + overlaid error charts
  /orgs/[id]/members     add (user id + role), inline role change,
                         remove; role badges
  /orgs/[id]/audit       filterable table (action dropdown from
                         /audit/actions), color-coded badges, refresh
  /orgs/[id]/settings    rename, billing tier, danger-zone delete
  /simulations/**        20 interactive demo pages (nav: ins, dvl, ekf,
        lbl, usbl, tan, monte-carlo, allan; comms: modulation, ofdm,
        mac, channel, link-budget, fec, spectrum, relay, lpi, doppler,
        routing; ml: channel/ins/anomaly) — each posts real config to
        its backend endpoint and renders Plotly results. NO client-side
        mock physics.

═══════════════════════════════════════════════════════════════════
QUALITY BAR
═══════════════════════════════════════════════════════════════════
- pytest suite covering: EKF fusion (structure, improvement >10x, all
  sensors fire, seed robustness), Doppler (shift signs, round-trip,
  compensation floors), modulation round-trip for all schemes, mission
  validation (every bound), DVL/INS behavior. Tests must assert against
  the REAL implemented API — never write tests for imagined interfaces.
- docker-compose up must yield a working stack; alembic upgrade head +
  seed must produce a demo tenant.
- Acceptance walk-through: login → create project → create mission →
  import waypoints → launch full-fusion run → watch live progress →
  open results → see EKF beat INS >10x → export CSV → compare two runs
  → check audit log shows every step.
```

---

# PART 3 — IMPLEMENTATION PLAN (EXECUTED)

| Step | Work | Status |
|------|------|--------|
| 1 | This document | ✅ |
| 2 | Org settings page (G1) | ✅ `/orgs/[id]/settings` |
| 3 | Waypoint file import (G2) — backend endpoint + mission-page upload UI | ✅ |
| 4 | Run comparison view (G3) | ✅ `/missions/[mid]/compare` |
| 5 | **Backend boot crash fix** — 5 missing sim functions implemented | ✅ |
| 6 | **6 latent bugs fixed** (LPI overflow/precedence, routing NameError, INS serialization, DVL wrapper, broken seed) | ✅ |
| 7 | Legacy test repair (Q1) — test_dvl/test_ins/conftest fixed, test_api_integration rewritten (33 tests), 2 unfixable files deleted | ✅ |
| 8 | Full verification pass | ✅ **116/116 tests pass** |

## Critical discoveries during implementation (verified live)

The test-repair pass surfaced that the platform was **not actually bootable**:
`app/api/simulations.py` imported three functions that never existed
(`simulate_tan_navigation`, `simulate_usbl_positioning`,
`simulate_imu_measurements`), crashing FastAPI at import time. Two more
endpoints (`lpi-waveforms`, `routing`) imported nonexistent functions at
request time. The seed script used six nonexistent model fields. All are now
implemented/fixed and covered by tests; the backend boots with 103 OpenAPI
paths and all 9 previously-broken endpoints verified returning 200 with
real payloads (full-fusion returns 506 KB of trajectory data).

Deferred (documented, not blocking full functionality): MATLAB/HDF5
export completion (G4), Playwright E2E (Q2), notifications (Q3),
mobile pass (Q4).
