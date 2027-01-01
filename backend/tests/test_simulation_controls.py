"""End-to-end checks for the INS, DVL and Monte Carlo demo contracts."""

import json
from copy import deepcopy

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.simulations import router
from app.core.security import get_optional_user
from app.db.session import get_db
from app.schemas.simulation_run import SimulationRunCreate
from app.sim.dvl import compute_altitude_from_depth
from app.sim.monte_carlo import (
    MonteCarloConfig,
    MonteCarloEngine,
    MonteCarloSimulator,
    run_monte_carlo,
)
from app.sim.runner import run_simulation


@pytest.fixture(scope="module")
def client():
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_optional_user] = lambda: None
    with TestClient(app) as api:
        yield api


def post(client, route, payload):
    response = client.post(f"/simulations/run/{route}", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("dt", [0.25, 1.0])
def test_ins_uses_ui_duration_step_and_per_sample_noise(client, dt):
    request = dict(duration_s=60, dt=dt, gyro_noise_rad_s=0.0002, accel_noise_m_s2=0.0005, seed=314)
    data = post(client, "ins-drift", request)
    trajectory = data["true_trajectory"]
    assert len(trajectory) == 60 / dt + 1
    assert trajectory[-1]["time"] == data["duration_s"] == 60
    assert trajectory[-1]["position"] == [120, 0, -50]
    assert data["errors"]["distance_traveled_m"] == pytest.approx(120)
    imu = data["imu_config"]
    assert imu["rate_hz"] == 1 / dt
    assert imu["gyro_noise_rad_s"] == pytest.approx(request["gyro_noise_rad_s"])
    assert imu["accel_noise_m_s2"] == pytest.approx(request["accel_noise_m_s2"])
    assert imu["gyro_noise_density"] == pytest.approx(np.degrees(0.0002) * np.sqrt(3600 * dt))
    assert imu["accel_noise_density"] == pytest.approx(0.0005 * np.sqrt(dt) / 9.81)

    for key in ("gyro_noise_rad_s", "accel_noise_m_s2"):
        changed = run_simulation({**request, key: 0.0})
        assert changed["imu_config"][key] == 0
        assert changed["errors"]["final_horizontal_error_m"] != data["errors"]["final_horizontal_error_m"]


def test_duration_and_legacy_endpoints():
    short = run_simulation(dict(duration_s=0.3, dt=0.1, seed=1))
    assert len(short["true_trajectory"]) == 4
    assert short["true_trajectory"][-1]["time"] == pytest.approx(0.3)
    long = run_simulation(dict(duration_s=3600, dt=1.0, seed=1))
    assert long["true_trajectory"][-1]["time"] == 3600
    legacy = run_simulation(dict(
        seed=1, imu_grade="navigation",
        trajectory=dict(start=[3, 1], end=[3, 31], speed=3, dt=0.5)
    ))
    assert legacy["true_trajectory"][-1]["position"] == [3, 31, -50]
    assert legacy["duration_s"] == 10
    assert legacy["imu_config"]["gyro_noise_density"] == 0.001


def test_dvl_altitude_noise_and_valid_measurements(client):
    assert compute_altitude_from_depth(-50, -100) == 50
    assert compute_altitude_from_depth(-100, -50) < 0
    request = dict(duration_s=60, dt=0.5, dvl_noise_ms=0.005, altitude_m=50, seed=314)
    data = post(client, "dvl-aiding", request)
    assert data["duration_s"] == data["true_trajectory"][-1]["time"] == 60
    assert data["dvl_config"]["velocity_noise_std"] == 0.005
    assert data["dvl_config"]["altitude_m"] == 50
    assert data["dvl_config"]["sample_rate_hz"] == 2
    measurements = data["dvl_velocities"]
    assert len(measurements) == len(data["true_trajectory"]) == 121
    assert measurements[0] is None
    valid = [v for v in measurements if v is not None]
    assert 0 < len(valid) <= 120
    assert data["measurement_counts"] == {"dvl_attempts": 120, "dvl_updates": len(valid)}
    assert np.asarray(valid).shape == (len(valid), 3)

    noisier = post(client, "dvl-aiding", {**request, "dvl_noise_ms": 0.02})
    assert noisier["ins_trajectory"] == data["ins_trajectory"]
    assert noisier["dvl_velocities"] != measurements
    assert noisier["aided_trajectory"] != data["aided_trajectory"]
    no_lock = post(client, "dvl-aiding", {**request, "altitude_m": 500})
    assert no_lock["measurement_counts"]["dvl_updates"] == 0
    assert no_lock["dvl_velocities"] == [None] * len(measurements)
    assert no_lock["aided_trajectory"] == no_lock["ins_trajectory"]
    assert no_lock["improvement"]["improvement_factor"] == 1.0


def test_legacy_dvl_retains_original_survey():
    data = run_simulation(dict(simulation_type="dvl_aiding", trajectory={"dt": 2}, seed=2))
    assert len(data["true_trajectory"]) == 7 * 126
    assert data["true_trajectory"][-1]["position"] == [500, 300, -50]
    assert data["measurement_counts"]["dvl_updates"] > 0


@pytest.mark.parametrize("engine", ["ins_drift", "dvl_aiding"])
def test_direct_and_queued_monte_carlo_match_seeded_runs(client, engine):
    request = dict(
        simulation_type=engine, n_runs=3, sample_trajectories=10, parallel=False,
        seed=0, duration_s=110, dt=0.5, gyro_noise_rad_s=0.0002,
        accel_noise_m_s2=0.001, altitude_m=40, dvl_noise_ms=0.008,
        imu_config={"noise_factor": 1.5},
    )
    direct = post(client, "monte-carlo", request)
    queued = SimulationRunCreate(simulation_type="monte_carlo", parameters=request)
    assert queued.parameters["num_runs"] == 3
    # Match the worker's legacy default seed handling, including an explicit zero.
    worker = MonteCarloSimulator(MonteCarloConfig(
        n_runs=queued.parameters["num_runs"], seed_base=request["seed"] or 42, parallel=False
    ))
    worker.base_config = queued.parameters
    progress = []
    summary = worker.run_analysis(lambda i, n: progress.append((i, n)))
    assert progress == [(1, 3), (2, 3), (3, 3)]
    assert summary["summary_statistics"] == direct["report"]["detailed_statistics"]
    assert len(direct["sample_trajectories"]) == request["n_runs"]
    expected_errors, expected_drift = [], []
    for i, sample in enumerate(direct["sample_trajectories"]):
        seed = request["seed"] + i
        factor = 1.5 * np.random.default_rng(seed).uniform(0.8, 1.2)
        single = run_simulation({**request, "seed": seed, "imu_config": {"noise_factor": factor}})
        if engine == "ins_drift":
            error = single["errors"]["final_horizontal_error_m"]
            drift = single["errors"]["drift_percent"]
        else:
            error = single["improvement"]["dvl_aided_final_error_m"]
            drift = single["improvement"]["dvl_aided_drift_percent"]
        assert error > 0
        expected_errors.append(error)
        expected_drift.append(drift)
        north, east, _ = direct["results"]["final_errors"][i]
        assert np.hypot(north, east) == pytest.approx(error)
        assert len(sample["x"]) == len(sample["y"]) == 200
        assert sample["x"][-1] == east
        assert sample["y"][-1] == north
        assert sample["x"][0] == sample["y"][0] == 0
    assert summary["mean_final_error"] == pytest.approx(np.mean(expected_errors))
    assert summary["std_final_error"] == pytest.approx(np.std(expected_errors))
    assert summary["cep_50"] == pytest.approx(np.median(expected_errors))
    assert summary["cep_95"] == pytest.approx(np.percentile(expected_errors, 95))
    assert direct["results"]["drift_percentages"] == pytest.approx(expected_drift)
    assert direct["results"]["cep_values"] == pytest.approx(expected_errors)
    assert sum(direct["report"]["histograms"]["final_errors_bins"]) == len(expected_errors)
    json.dumps(summary, allow_nan=False)


def test_sampling_does_not_repeat_simulations_or_mutate_nested_options(client, monkeypatch):
    from app.sim import runner

    calls = []

    def record(config):
        calls.append(config)
        return run_simulation(config)

    monkeypatch.setattr(runner, "run_simulation", record)
    base = dict(n_runs=2, parallel=False, duration_s=3, dt=1, imu_config={"noise_factor": 2.0})
    post(client, "monte-carlo", base)
    assert len(calls) == 2
    assert calls[0]["imu_config"] != calls[1]["imu_config"]
    original = deepcopy(base)
    engine = MonteCarloEngine(MonteCarloConfig.from_request(base))
    first = engine._create_run_config(base, 0)
    second = engine._create_run_config(base, 1)
    assert first["imu_config"] != second["imu_config"]
    assert base == original


def test_seeded_monte_carlo_without_random_scaling_matches_single_runs(client):
    request = dict(
        num_runs=2, parallel=False, duration_s=10, dt=1, seed=13,
        gyro_noise_rad_s=0.000003, randomize_noise=False, sample_trajectories=0,
    )
    batch = post(client, "monte-carlo", request)
    assert batch["sample_trajectories"] == []
    for index, vector in enumerate(batch["results"]["final_errors"]):
        single = post(client, "ins-drift", {**request, "seed": 13 + index})
        assert vector == single["errors"]["position_errors"][-1]


def test_fixed_bias_option_preserves_explicit_bias_and_does_not_add_random_bias():
    engine = MonteCarloEngine(MonteCarloConfig(randomize_biases=False, randomize_noise=False))
    config = engine._create_run_config({"imu_config": {"gyro_bias_init": [1e-6, 0, 0]}}, 0)
    assert config["imu_config"]["accel_bias_init"] == [0, 0, 0]
    assert config["imu_config"]["gyro_bias_init"] == [1e-6, 0, 0]


def test_parallel_results_keep_seed_order():
    base = dict(simulation_type="dvl_aiding", duration_s=12, dt=0.5, altitude_m=30)
    options = dict(n_runs=4, n_workers=2, sample_trajectories=2)
    sequential = run_monte_carlo(MonteCarloConfig(parallel=False, **options), base)
    parallel = run_monte_carlo(MonteCarloConfig(parallel=True, **options), base)
    assert parallel.to_dict() == sequential.to_dict()
    assert parallel.sample_trajectories == sequential.sample_trajectories


@pytest.mark.parametrize("route, invalid", [
    ("ins-drift", {"dt": 0}),
    ("ins-drift", {"duration_s": None}),
    ("ins-drift", {"duration_s": 1, "dt": 0.3}),
    ("ins-drift", {"duration_s": 1000, "dt": 0.0001}),
    ("ins-drift", {"duration_s": 10, "trajectory": {"end": [20, 0]}}),
    ("ins-drift", {"dt": 1, "trajectory": {"dt": 0.5}}),
    ("ins-drift", {"trajectory": {"start": [1]}}),
    ("ins-drift", {"trajectory": {"speed": 0}}),
    ("ins-drift", {"gyro_noise_rad_s": -0.1}),
    ("ins-drift", {"accel_noise_m_s2": "bad"}),
    ("dvl-aiding", {"dvl_noise_ms": -1}),
    ("dvl-aiding", {"altitude_m": -1}),
    ("dvl-aiding", {"trajectory": None}),
    ("monte-carlo", {"n_runs": 0}),
    ("monte-carlo", {"n_runs": 2, "num_runs": 3}),
    ("monte-carlo", {"imu_config": {"noise_factor": -1}}),
    ("monte-carlo", {"parallel": "yes"}),
])
def test_invalid_controls_return_422(client, route, invalid):
    response = client.post(f"/simulations/run/{route}", json=invalid)
    assert response.status_code == 422
    assert response.json()["detail"]


def test_unsupported_engine_is_rejected_before_submission(client):
    payload = {"simulation_type": "lbl_positioning"}
    response = client.post("/simulations/run/monte-carlo", json=payload)
    assert response.status_code == 400
    with pytest.raises(ValueError, match="Unsupported simulation type"):
        SimulationRunCreate(simulation_type="monte_carlo", parameters=payload)
    worker = MonteCarloSimulator(MonteCarloConfig(n_runs=1))
    worker.base_config = payload
    with pytest.raises(ValueError, match="Unsupported simulation type"):
        worker.run_analysis()


def test_missing_metrics_never_become_zero_error(monkeypatch):
    from app.sim import runner

    monkeypatch.setattr(runner, "run_simulation", lambda _: {"improvement": {}})
    worker = MonteCarloSimulator(MonteCarloConfig(n_runs=1))
    worker.base_config = {"simulation_type": "dvl_aiding"}
    with pytest.raises(KeyError, match="dvl_aided_final_error_m"):
        worker.run_analysis()
