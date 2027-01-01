"""Small replay checks for the navigation demos and their compatibility wrappers."""

from types import SimpleNamespace

import numpy as np
import pytest
from fastapi import HTTPException

from app.api import simulations as api
from app.sim import lbl
from app.sim.imu import IMUConfig, IMUSimulator
from app.sim.ins import simulate_ins_trajectory
from app.sim.monte_carlo import MonteCarloSimulator
from app.sim.motion import TrajectoryGenerator
from app.sim.runner import SimulationRunner


def short_track():
    return TrajectoryGenerator.straight_line(np.zeros(2), np.array([2.0, 0.0]), speed=1, dt=1)


def test_lbl_replays_initial_guesses_and_preserves_range_noise(monkeypatch):
    track = short_track()
    monkeypatch.setattr(TrajectoryGenerator, "circular_path", lambda **kwargs: track)
    solve = lbl.LBLSimulator.compute_position
    observations = []

    def record(self, ranges, initial_guess):
        # Two different guesses can converge to the same solution. Check both inputs.
        observations.append((ranges, initial_guess.tolist()))
        return solve(self, ranges, initial_guess)

    monkeypatch.setattr(lbl.LBLSimulator, "compute_position", record)

    def replay(seed):
        observations.clear()
        result = api.run_lbl_positioning_simulation({"seed": seed})
        assert result["num_valid_measurements"] == len(track)
        ranges, guesses = zip(*observations)
        return result["lbl_positions"], ranges, guesses

    positions, ranges, guesses = replay(0)
    other_positions, other_ranges, other_guesses = replay(1)
    assert replay(0) == (positions, ranges, guesses)
    assert positions != other_positions
    assert ranges != other_ranges
    assert guesses != other_guesses

    array = lbl.LBLConfig.square_array(center=np.zeros(2), size=500, depth=-80)
    sensor = lbl.LBLSimulator(array, seed=0)
    assert ranges == tuple(sensor.measure_ranges(state.position) for state in track)


def test_legacy_lbl_seed_changes_measurements_on_the_same_test_track(monkeypatch):
    # The fixed 50 x 50 geometry map is independent of measurement noise.
    monkeypatch.setattr(lbl, "compute_gdop", lambda *_: 1.0)
    request = {"seed": 0, "num_positions": 2}
    first = api.simulate_lbl_positioning(request)
    changed = api.simulate_lbl_positioning({**request, "seed": 11})
    assert first["true_positions"] == changed["true_positions"]
    assert first["estimated_positions"] != changed["estimated_positions"]
    assert (
        api.simulate_lbl_positioning(request)["estimated_positions"] == first["estimated_positions"]
    )


def test_initial_misalignment_is_repeatable_and_independent_of_sensor_noise():
    def initialize(perfect):
        imu = IMUSimulator(IMUConfig(), seed=0)
        states, _ = simulate_ins_trajectory(short_track(), imu, initial_alignment_perfect=perfect)
        return states[0].attitude.tolist(), imu.rng.normal(size=3).tolist()

    misaligned = initialize(False)
    perfect = initialize(True)
    assert initialize(False) == misaligned
    assert perfect[0] != misaligned[0]
    assert perfect[1] == misaligned[1]


def test_explicit_zero_takes_precedence_over_defaults():
    assert SimulationRunner({"seed": 0}).seed == 0
    assert SimulationRunner({"seed": 42}, seed=0).seed == 0
    assert MonteCarloSimulator(SimpleNamespace(num_runs=2, seed=0)).config.seed_base == 0
    assert MonteCarloSimulator(SimpleNamespace(num_runs=2, seed=None)).config.seed_base == 42


@pytest.mark.parametrize(
    "demo,request_body,field",
    [
        (api.run_usbl_simulation, {"num_fixes": 10}, "measured_position"),
        (api.run_imu_characterization, {"duration": 10, "sample_rate": 10}, "gyro"),
        (api.run_tan_simulation, {"duration": 200, "grid_resolution": 25}, "tan_estimate"),
    ],
)
def test_sensor_demos_keep_default_stream_and_honor_zero(demo, request_body, field):
    default = demo(request_body)[field]
    assert demo({**request_body, "seed": 42})[field] == default
    seeded = demo({**request_body, "seed": 0})[field]
    assert seeded != default
    assert demo({**request_body, "seed": 0})[field] == seeded


def test_legacy_ins_and_dvl_replay_both_sources_of_noise():
    request = {"duration_s": 3, "seed": 0}
    changed = {**request, "seed": 1}
    ins = api.simulate_ins_drift(request)
    assert api.simulate_ins_drift(request) == ins
    assert api.simulate_ins_drift(changed)["position_error_m"] != ins["position_error_m"]
    dvl = api.simulate_dvl_aiding(request)
    assert api.simulate_dvl_aiding(request) == dvl
    assert api.simulate_dvl_aiding(changed)["dvl_velocities"] != dvl["dvl_velocities"]
    no_lock = api.simulate_dvl_aiding({**request, "altitude_m": 600})
    assert no_lock["ins_only_trajectory"] == no_lock["dvl_aided_trajectory"]


def test_allan_axis_seed_offsets_preserve_defaults(monkeypatch):
    seeds = []

    def generate(*args, seed):
        seeds.append(seed)
        return 0.0

    monkeypatch.setattr(api, "generate_imu_sample_data", generate)
    monkeypatch.setattr(api, "characterize_imu_from_data", lambda *_: {})
    request = {"duration_hours": 0.01, "rate_hz": 1}
    api.analyze_allan_variance(request)
    assert seeds == [42, 100, 43, 101, 44, 102]
    seeds.clear()
    api.analyze_allan_variance({**request, "seed": 0})
    assert seeds == [0, 58, 1, 59, 2, 60]


@pytest.mark.parametrize("seed", [True, -1, 1.2, "42", [42]])
def test_bad_seed_is_a_client_error_before_simulation(seed):
    for demo in (api.run_lbl_positioning_simulation, api.run_usbl_simulation):
        with pytest.raises(HTTPException) as error:
            demo({"seed": seed})
        assert error.value.status_code == 422


def test_legacy_lbl_array_noise_and_partial_visibility():
    positions = [np.array([x, 0.0, 0.0]) for x in (100.0, 30000.0, 200.0, 500.0)]
    receiver = np.array([0.0, 0.0, -50.0])

    def sample(level, seed):
        options = lbl.SimpleLBLConfig(range_noise_std_m=level)
        return lbl.LBLArray(options, positions, seed=seed).measure_ranges(receiver)

    noiseless = sample(0, 0)
    assert noiseless["indices"] == [0, 2, 3]
    assert noiseless == sample(0, 41)
    assert noiseless["ranges"] != sample(0.5, 0)["ranges"]


@pytest.mark.parametrize(
    "invalid",
    [
        {"range_noise_m": -1},
        {"range_noise_m": "0"},
        {"baseline_length_m": 0},
        {"num_transponders": 2},
        {"num_positions": False},
        {"num_positions": 10001},
    ],
)
def test_legacy_array_rejects_invalid_configuration(invalid):
    with pytest.raises(HTTPException) as exc:
        api.simulate_lbl_positioning(invalid)
    assert exc.value.status_code == 422
