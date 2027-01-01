"""Exercise fallback paths even if a host has TensorFlow installed."""

import pytest
from pydantic import ValidationError

from app.api import ml_models as api


@pytest.fixture(autouse=True)
def analytic_only(monkeypatch):
    monkeypatch.setattr(api, "ML_AVAILABLE", False)


def detect(**changes):
    fields = dict(
        timestamp=0,
        gyro=[0.1, 0.05, 0.02],
        accel=[0.5, 0.2, 9.8],
        dvl_velocity=[2, 1, 0],
        dvl_altitude=40,
        dvl_bottom_lock=True,
        depth=-50,
        pressure=5,
    )
    return api.detect_sensor_anomaly(api.SensorReadingRequest(**(fields | changes)))


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"depth": 50, "pressure": 500000},
        {"depth": 50, "pressure_unit": "bar"},
        {"depth": -50, "pressure": 500000, "pressure_unit": "Pa"},
    ],
)
def test_nominal_and_legacy_packet_units(changes):
    response = detect(**changes)
    assert response.model_status == "analytic_fallback"
    assert response.severity == "normal"
    assert response.indicators["depth_pressure"] == 0
    assert response.reconstruction_error is None


@pytest.mark.parametrize(
    ("changes", "indicator", "severity"),
    [
        ({"gyro": [2, 0, 0]}, "gyro", "critical"),
        ({"pressure": 0}, "depth_pressure", "critical"),
        ({"pressure": 55}, "depth_pressure", "critical"),
        ({"dvl_bottom_lock": False}, "velocity_without_lock", "warning"),
    ],
)
def test_trigger_explained(changes, indicator, severity):
    response = detect(**changes)
    assert response.is_anomaly and response.severity == severity
    assert response.indicators[indicator] == response.anomaly_score


@pytest.mark.parametrize(
    "changes",
    [
        {"pressure_unit": "psi"},
        {"pressure": -1},
        {"accel": []},
        {"gyro": [0, 1]},
        {"dvl_velocity": [0, 0, float("nan")]},
        {"acoustic_ranges": [float("inf")]},
        {"depth": 1e99},
    ],
)
def test_invalid_sensor_packets(changes):
    with pytest.raises(ValidationError):
        detect(**changes)


def correct(**changes):
    data = dict(
        gyro_readings=[[0, 0, 0]],
        accel_readings=[[0, 0, -9.81]],
        current_position=[50, 100, -50],
        current_velocity=[1, 0, 0],
        current_attitude=[0, 0, 0],
        depth=-50,
        mission_duration=120,
    )
    return api.correct_ins_errors(api.INSCorrectionRequest(**(data | changes)))


def test_level_and_initial_state_no_spurious_change():
    for response in (correct(), correct(gyro_readings=[[1, 1, 1]], mission_duration=0)):
        assert response.model_status == "analytic_fallback"
        assert response.corrected_position == [50, 100, -50]
        assert response.predicted_errors["attitude"] == [0, 0, 0]


@pytest.mark.parametrize(
    "changes",
    [
        {"accel_readings": []},
        {"gyro_readings": [[0], [0]]},
        {"gyro_readings": [[0, 0, 0], [0, 0, 0]]},
        {"current_position": [0]},
        {"mission_duration": -1},
        {"current_velocity": [0, 0, 0, 0]},
    ],
)
def test_invalid_ins_histories(changes):
    with pytest.raises(ValidationError):
        correct(**changes)


def test_channel_uses_recent_three_and_signed_doppler():
    request = api.ChannelPredictionRequest(
        recent_measurements=[
            dict(
                coherence_bandwidth_hz=8000,
                delay_spread_s=0.002,
                doppler_shift_hz=-30,
                path_loss_db=62,
                snr_db=snr,
            )
            for snr in [100, 10, 20, 30]
        ]
    )
    result = api.predict_channel_state(request)
    assert result.predicted_channel["snr_db"] == 23
    assert result.model_status == "analytic_fallback"
    assert "Doppler" in result.recommendation
