"""
Test suite for the Doppler effect simulation module.
"""
import numpy as np
import pytest

from app.sim.comms.doppler_effect import (
    DopplerConfig,
    calculate_doppler_shift,
    generate_doppler_shifted_signal,
    simulate_doppler_compensation,
    analyze_doppler_impact,
)


class TestDopplerShift:
    def test_positive_velocity_positive_shift(self):
        """Approaching motion produces a positive frequency shift."""
        shift = calculate_doppler_shift(25000.0, 2.0, 1500.0)
        assert shift > 0
        # f * v / c = 25000 * 2 / 1500 ~= 33.3 Hz
        assert abs(shift - 33.33) < 0.1

    def test_zero_velocity_zero_shift(self):
        assert calculate_doppler_shift(25000.0, 0.0, 1500.0) == 0.0

    def test_negative_velocity_negative_shift(self):
        assert calculate_doppler_shift(25000.0, -2.0, 1500.0) < 0


class TestSignalGeneration:
    def test_structure(self):
        cfg = DopplerConfig(duration_s=1.0)
        result = generate_doppler_shifted_signal(cfg)
        for key in ("doppler_analysis", "velocity_estimation", "time_series", "spectrum", "metrics"):
            assert key in result

    def test_velocity_estimation_reasonable(self):
        cfg = DopplerConfig(relative_velocity_ms=2.0, duration_s=2.0)
        result = generate_doppler_shifted_signal(cfg)
        est = result["velocity_estimation"]["estimated_velocity_ms"]
        # FFT-based estimate should be in the right ballpark
        assert abs(est - 2.0) < 2.0

    @pytest.mark.parametrize("mod", ["cw", "bpsk", "fsk"])
    def test_modulation_types(self, mod):
        cfg = DopplerConfig(duration_s=0.5, modulation=mod)
        result = generate_doppler_shifted_signal(cfg)
        assert len(result["time_series"]["tx_signal"]) > 0


class TestCompensation:
    @pytest.mark.parametrize("method,min_eff", [
        ("frequency_tracking", 90.0),
        ("resampling", 95.0),
        ("pilot_tones", 98.0),
    ])
    def test_compensation_effectiveness(self, method, min_eff):
        cfg = DopplerConfig(duration_s=0.5)
        result = simulate_doppler_compensation(cfg, method)
        assert result["compensation"]["effectiveness_percent"] >= min_eff
        assert abs(result["compensation"]["residual_shift_hz"]) < abs(
            result["compensation"]["original_shift_hz"]
        )


class TestImpactAnalysis:
    def test_velocity_sweep(self):
        result = analyze_doppler_impact(carrier_freq=25000.0, velocity_range=(-5, 5), num_points=20)
        assert len(result["results"]["velocities_ms"]) == 20
        assert result["summary"]["max_shift_hz"] > 0
