"""
Test suite for Mission schema input validation.
"""
import pytest
from pydantic import ValidationError

from app.schemas.mission import MissionCreate, MissionUpdate


class TestWaypointValidation:
    def test_valid_waypoints_accepted(self):
        m = MissionCreate(
            name="Test",
            waypoints=[
                {"lat": 45.0, "lon": -120.0, "depth": 100, "time": 0},
                {"lat": 45.1, "lon": -120.1, "depth": 150, "time": 300},
            ],
        )
        assert len(m.waypoints) == 2

    def test_latitude_out_of_range_rejected(self):
        with pytest.raises(ValidationError):
            MissionCreate(name="T", waypoints=[{"lat": 100.0, "lon": 0.0}])

    def test_longitude_out_of_range_rejected(self):
        with pytest.raises(ValidationError):
            MissionCreate(name="T", waypoints=[{"lat": 0.0, "lon": 200.0}])

    def test_excessive_depth_rejected(self):
        with pytest.raises(ValidationError):
            MissionCreate(name="T", waypoints=[{"depth": 20000}])

    def test_negative_time_rejected(self):
        with pytest.raises(ValidationError):
            MissionCreate(name="T", waypoints=[{"time": -5}])

    def test_empty_waypoints_ok(self):
        m = MissionCreate(name="T", waypoints=None)
        assert m.waypoints is None


class TestDurationValidation:
    def test_positive_duration_ok(self):
        m = MissionCreate(name="T", mission_duration_estimate_s=3600)
        assert m.mission_duration_estimate_s == 3600

    def test_negative_duration_rejected(self):
        with pytest.raises(ValidationError):
            MissionCreate(name="T", mission_duration_estimate_s=-1)

    def test_excessive_duration_rejected(self):
        with pytest.raises(ValidationError):
            MissionCreate(name="T", mission_duration_estimate_s=3_000_000)


class TestSensorConfigValidation:
    @pytest.mark.parametrize("grade", ["consumer", "tactical", "navigation"])
    def test_valid_imu_grades(self, grade):
        m = MissionCreate(name="T", sensor_config={"imu_grade": grade})
        assert m.sensor_config["imu_grade"] == grade

    def test_invalid_imu_grade_rejected(self):
        with pytest.raises(ValidationError):
            MissionCreate(name="T", sensor_config={"imu_grade": "military"})


class TestMissionUpdateValidation:
    def test_update_applies_same_validators(self):
        with pytest.raises(ValidationError):
            MissionUpdate(waypoints=[{"lat": 999, "lon": 0}])

    def test_update_partial_ok(self):
        u = MissionUpdate(name="Renamed")
        assert u.name == "Renamed"
