"""
Test suite for the full 15-state EKF sensor fusion demo.

Verifies that multi-sensor fusion (IMU + DVL + LBL + pressure) dramatically
bounds the unbounded INS drift, and that the result structure is complete and
stable across random seeds.
"""
import numpy as np
import pytest

from app.sim.runner import SimulationRunner


class TestFullFusion:
    """Tests for run_full_fusion_demo."""

    def test_returns_complete_structure(self):
        """Result must contain all expected top-level keys."""
        runner = SimulationRunner(
            {"simulation_type": "full_fusion", "trajectory": {"dt": 1.0}}, seed=42
        )
        result = runner.run_full_fusion_demo()

        assert result["type"] == "full_fusion"
        assert "true_trajectory" in result
        assert "ins_trajectory" in result
        assert "ekf_trajectory" in result
        assert "errors" in result
        assert "improvement" in result
        assert "measurement_counts" in result

        errors = result["errors"]
        for key in (
            "ins_horizontal_error_m",
            "ekf_horizontal_error_m",
            "position_uncertainty_1sigma_m",
            "ins_final_error_m",
            "ekf_final_error_m",
        ):
            assert key in errors

    def test_ekf_beats_ins(self):
        """EKF fused error must be far smaller than INS-only drift."""
        runner = SimulationRunner(
            {"simulation_type": "full_fusion", "trajectory": {"dt": 1.0}}, seed=42
        )
        result = runner.run_full_fusion_demo()

        ins_final = result["errors"]["ins_final_error_m"]
        ekf_final = result["errors"]["ekf_final_error_m"]

        # INS should drift to tens/hundreds of meters; EKF should stay small.
        assert ins_final > 50.0
        assert ekf_final < 15.0
        assert result["improvement"]["position_improvement_factor"] > 10.0

    def test_all_sensors_fire(self):
        """DVL, LBL, and pressure updates should all occur."""
        runner = SimulationRunner(
            {"simulation_type": "full_fusion", "trajectory": {"dt": 1.0}}, seed=42
        )
        result = runner.run_full_fusion_demo()
        counts = result["measurement_counts"]

        assert counts["imu_predictions"] > 0
        assert counts["dvl_updates"] > 0
        assert counts["lbl_updates"] > 0
        assert counts["pressure_updates"] > 0

    def test_trajectory_lengths_consistent(self):
        """True, INS, and EKF trajectories must be aligned in length."""
        runner = SimulationRunner(
            {"simulation_type": "full_fusion", "trajectory": {"dt": 1.0}}, seed=7
        )
        result = runner.run_full_fusion_demo()

        n_true = len(result["true_trajectory"])
        n_ins = len(result["ins_trajectory"])
        n_ekf = len(result["ekf_trajectory"])
        n_err = len(result["errors"]["ekf_horizontal_error_m"])

        assert n_true == n_ins == n_ekf == n_err

    @pytest.mark.parametrize("seed", [1, 42, 100, 2024])
    def test_robust_across_seeds(self, seed):
        """Fusion quality should be stable (low variance) across seeds."""
        runner = SimulationRunner(
            {"simulation_type": "full_fusion", "trajectory": {"dt": 1.0}}, seed=seed
        )
        result = runner.run_full_fusion_demo()
        rms = result["errors"]["ekf_rms_error_m"]
        # RMS should consistently be single-digit / low-tens of meters.
        assert rms < 15.0

    def test_via_run_simulation_dispatch(self):
        """The full_fusion type should be reachable through run_simulation()."""
        from app.sim.runner import run_simulation

        result = run_simulation(
            {"simulation_type": "full_fusion", "trajectory": {"dt": 1.0}, "seed": 42}
        )
        assert result["type"] == "full_fusion"
        assert result["errors"]["ekf_final_error_m"] < 15.0
