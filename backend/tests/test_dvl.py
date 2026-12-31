"""
Test suite for DVL (Doppler Velocity Log) module.

Tests:
- DVL initialization
- Velocity measurements
- Bottom lock detection
- Altitude constraints
- Noise characteristics
"""
import numpy as np
import pytest

from app.sim.dvl import DVL, DVLConfig, DVLMeasurement


class TestDVLInitialization:
    """Test DVL initialization and configuration."""

    def test_default_initialization(self):
        """Test DVL with default configuration."""
        dvl = DVL()

        assert dvl.config.velocity_noise_std_ms > 0
        assert dvl.config.max_altitude_m > 0
        assert dvl.config.min_altitude_m >= 0

    def test_custom_config(self):
        """Test DVL with custom configuration."""
        config = DVLConfig(
            velocity_noise_std_ms=0.01,
            max_altitude_m=200.0,
            min_altitude_m=2.0
        )
        dvl = DVL(config)

        assert dvl.config.velocity_noise_std_ms == 0.01
        assert dvl.config.max_altitude_m == 200.0
        assert dvl.config.min_altitude_m == 2.0


class TestDVLMeasurement:
    """Test DVL velocity measurements."""

    def test_measurement_at_valid_altitude(self):
        """Test DVL measurement at valid altitude."""
        dvl = DVL()

        true_velocity = np.array([1.0, 0.5, 0.0])
        altitude = 50.0
        orientation = np.eye(3)

        measurement = dvl.measure(true_velocity, altitude, orientation)

        assert isinstance(measurement, DVLMeasurement)
        assert measurement.bottom_lock is True
        assert measurement.altitude == altitude
        assert len(measurement.velocity) == 3

    def test_measurement_accuracy(self):
        """Test DVL measurement accuracy."""
        config = DVLConfig(velocity_noise_std_ms=0.001)  # Low noise
        dvl = DVL(config)

        true_velocity = np.array([2.0, 1.0, 0.5])
        altitude = 50.0
        orientation = np.eye(3)

        # Take multiple measurements
        measurements = []
        for _ in range(100):
            meas = dvl.measure(true_velocity, altitude, orientation)
            measurements.append(meas.velocity)

        # Compute mean
        mean_velocity = np.mean(measurements, axis=0)

        # Mean should be close to true velocity
        error = np.linalg.norm(mean_velocity - true_velocity)
        assert error < 0.1  # Within 0.1 m/s

    def test_noise_statistics(self):
        """Test that noise follows expected statistics."""
        config = DVLConfig(velocity_noise_std_ms=0.01)
        dvl = DVL(config)

        true_velocity = np.array([1.0, 1.0, 0.0])
        altitude = 50.0
        orientation = np.eye(3)

        # Take many measurements
        errors = []
        for _ in range(1000):
            meas = dvl.measure(true_velocity, altitude, orientation)
            error = meas.velocity - true_velocity
            errors.append(error)

        errors = np.array(errors)

        # Check standard deviation
        std_measured = np.std(errors, axis=0)

        # Should be close to configured noise level
        for std in std_measured:
            assert 0.005 < std < 0.015  # Within reasonable range of 0.01


class TestDVLBottomLock:
    """Test DVL bottom lock functionality."""

    def test_bottom_lock_at_valid_altitude(self):
        """Test bottom lock at valid altitude."""
        dvl = DVL()

        true_velocity = np.array([1.0, 0.0, 0.0])
        altitude = 50.0  # Within valid range
        orientation = np.eye(3)

        measurement = dvl.measure(true_velocity, altitude, orientation)

        assert measurement.bottom_lock is True

    def test_no_bottom_lock_above_max_altitude(self):
        """Test no bottom lock above maximum altitude."""
        config = DVLConfig(max_altitude_m=100.0)
        dvl = DVL(config)

        true_velocity = np.array([1.0, 0.0, 0.0])
        altitude = 150.0  # Above max
        orientation = np.eye(3)

        measurement = dvl.measure(true_velocity, altitude, orientation)

        assert measurement.bottom_lock is False
        assert np.allclose(measurement.velocity, [0, 0, 0])

    def test_no_bottom_lock_below_min_altitude(self):
        """Test no bottom lock below minimum altitude."""
        config = DVLConfig(min_altitude_m=5.0)
        dvl = DVL(config)

        true_velocity = np.array([1.0, 0.0, 0.0])
        altitude = 2.0  # Below min
        orientation = np.eye(3)

        measurement = dvl.measure(true_velocity, altitude, orientation)

        assert measurement.bottom_lock is False

    def test_bottom_lock_boundary_conditions(self):
        """Test bottom lock at boundary altitudes."""
        config = DVLConfig(min_altitude_m=5.0, max_altitude_m=100.0)
        dvl = DVL(config)

        true_velocity = np.array([1.0, 0.0, 0.0])
        orientation = np.eye(3)

        # At minimum altitude
        meas_min = dvl.measure(true_velocity, 5.0, orientation)
        assert meas_min.bottom_lock is True

        # At maximum altitude
        meas_max = dvl.measure(true_velocity, 100.0, orientation)
        assert meas_max.bottom_lock is True

        # Just below minimum
        meas_below = dvl.measure(true_velocity, 4.9, orientation)
        assert meas_below.bottom_lock is False

        # Just above maximum
        meas_above = dvl.measure(true_velocity, 100.1, orientation)
        assert meas_above.bottom_lock is False


class TestDVLOrientation:
    """Test DVL with different vehicle orientations."""

    def test_measurement_with_rotation(self):
        """Test DVL measurement with vehicle rotation."""
        dvl = DVL()

        # Velocity in vehicle frame
        true_velocity = np.array([1.0, 0.0, 0.0])

        # Rotation matrix (90° yaw)
        cos_90 = 0.0
        sin_90 = 1.0
        orientation = np.array([
            [cos_90, -sin_90, 0],
            [sin_90, cos_90, 0],
            [0, 0, 1]
        ])

        altitude = 50.0

        measurement = dvl.measure(true_velocity, altitude, orientation)

        # Measurement should account for orientation
        assert measurement.bottom_lock is True

    def test_measurement_with_pitch(self):
        """Test DVL with vehicle pitch."""
        dvl = DVL()

        true_velocity = np.array([1.0, 0.0, 0.0])

        # 45° pitch
        cos_45 = np.cos(np.radians(45))
        sin_45 = np.sin(np.radians(45))
        orientation = np.array([
            [cos_45, 0, sin_45],
            [0, 1, 0],
            [-sin_45, 0, cos_45]
        ])

        altitude = 50.0

        measurement = dvl.measure(true_velocity, altitude, orientation)

        assert measurement.bottom_lock is True


class TestDVLIntegration:
    """Integration tests for DVL in realistic scenarios."""

    def test_stationary_vehicle(self):
        """Test DVL measurements for stationary vehicle."""
        config = DVLConfig(velocity_noise_std_ms=0.005)
        dvl = DVL(config)

        true_velocity = np.array([0.0, 0.0, 0.0])
        altitude = 50.0
        orientation = np.eye(3)

        # Take multiple measurements
        velocities = []
        for _ in range(100):
            meas = dvl.measure(true_velocity, altitude, orientation)
            velocities.append(meas.velocity)

        velocities = np.array(velocities)

        # Mean should be close to zero
        mean_velocity = np.mean(velocities, axis=0)
        assert np.linalg.norm(mean_velocity) < 0.02

    def test_constant_velocity_trajectory(self):
        """Test DVL on constant velocity trajectory."""
        dvl = DVL()

        true_velocity = np.array([2.0, 1.0, 0.0])
        altitude = 50.0
        orientation = np.eye(3)

        # Measure over time
        dt = 0.1
        position = np.array([0.0, 0.0, -50.0])

        for _ in range(100):
            meas = dvl.measure(true_velocity, altitude, orientation)

            if meas.bottom_lock:
                # Integrate velocity to update position
                position += meas.velocity * dt

        # Position should have moved
        distance = np.linalg.norm(position[:2])  # XY distance
        assert distance > 10.0  # Should have traveled some distance

    def test_varying_altitude(self):
        """Test DVL with varying altitude."""
        config = DVLConfig(max_altitude_m=100.0)
        dvl = DVL(config)

        true_velocity = np.array([1.0, 0.0, 0.0])
        orientation = np.eye(3)

        # Vary altitude
        altitudes = np.linspace(10, 150, 50)
        bottom_lock_count = 0

        for alt in altitudes:
            meas = dvl.measure(true_velocity, alt, orientation)
            if meas.bottom_lock:
                bottom_lock_count += 1

        # Some measurements should have bottom lock, some shouldn't
        assert 0 < bottom_lock_count < len(altitudes)
        # Specifically, should have lock for altitudes <= 100m
        assert bottom_lock_count == sum(altitudes <= 100.0)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
