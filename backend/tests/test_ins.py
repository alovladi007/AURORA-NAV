"""
Test suite for INS (Inertial Navigation System) module.

Tests:
- INS initialization
- Position/velocity integration
- Attitude propagation
- Noise injection
- Bias stability
"""
import numpy as np
import pytest

from app.sim.ins import INS, IMUConfig


class TestINSInitialization:
    """Test INS initialization and configuration."""

    def test_default_initialization(self):
        """Test INS with default configuration."""
        ins = INS()

        assert np.allclose(ins.position, [0, 0, 0])
        assert np.allclose(ins.velocity, [0, 0, 0])
        assert np.allclose(ins.orientation, np.eye(3))

    def test_custom_imu_config(self):
        """Test INS with custom IMU configuration."""
        config = IMUConfig(
            gyro_noise_density=0.02,
            accel_noise_density=0.002,
            gyro_bias_instability=0.001,
            accel_bias_instability=0.0001
        )
        ins = INS(imu_config=config)

        assert ins.imu_config.gyro_noise_density == 0.02
        assert ins.imu_config.accel_noise_density == 0.002

    def test_initial_position_velocity(self):
        """Test INS with initial position and velocity."""
        initial_pos = np.array([100.0, 200.0, -50.0])
        initial_vel = np.array([1.0, 0.5, 0.0])

        ins = INS(initial_position=initial_pos, initial_velocity=initial_vel)

        assert np.allclose(ins.position, initial_pos)
        assert np.allclose(ins.velocity, initial_vel)


class TestINSPropagation:
    """Test INS position and velocity propagation."""

    def test_stationary_propagation(self):
        """Test INS remains stationary with zero inputs."""
        ins = INS()

        # A stationary accelerometer measures the specific force reacting to
        # gravity: f = -g = [0, 0, -9.81] in NED (down-positive) convention.
        accel = np.array([0.0, 0.0, -9.81])
        gyro = np.array([0.0, 0.0, 0.0])

        # Propagate for 10 steps
        dt = 0.1
        for _ in range(10):
            ins.update(accel, gyro, dt)

        # Should remain near origin (some drift due to noise)
        assert np.linalg.norm(ins.position) < 1.0  # Within 1m
        assert np.linalg.norm(ins.velocity) < 0.1  # Within 0.1 m/s

    def test_constant_velocity_propagation(self):
        """Test INS with constant velocity."""
        ins = INS()

        # Constant acceleration to reach velocity
        accel = np.array([1.0, 0.0, 0.0])
        gyro = np.array([0.0, 0.0, 0.0])
        dt = 1.0

        # Apply acceleration for 1 second
        ins.update(accel, gyro, dt)

        # Check velocity increased
        assert ins.velocity[0] > 0.5  # Should be close to 1 m/s

    def test_attitude_propagation(self):
        """Test attitude propagation with gyro inputs."""
        ins = INS()

        # Rotate around Z-axis
        accel = np.array([0.0, 0.0, 0.0])
        gyro = np.array([0.0, 0.0, 0.1])  # 0.1 rad/s yaw rate
        dt = 1.0

        # Propagate for several seconds
        for _ in range(10):
            ins.update(accel, gyro, dt)

        # Check that orientation changed (not identity matrix)
        assert not np.allclose(ins.orientation, np.eye(3))


class TestINSDrift:
    """Test INS drift characteristics."""

    def test_position_drift_over_time(self):
        """Test that position drifts over time with noise."""
        config = IMUConfig(
            gyro_noise_density=0.01,
            accel_noise_density=0.001,
            gyro_bias_instability=0.001,
            accel_bias_instability=0.0001
        )
        ins = INS(imu_config=config)

        # Stationary specific force (only noise and attitude leakage drive drift)
        accel = np.array([0.0, 0.0, -9.81])
        gyro = np.array([0.0, 0.0, 0.0])
        dt = 1.0

        # Propagate for 100 seconds
        for _ in range(100):
            ins.update(accel, gyro, dt)

        # Position should have drifted
        position_error = np.linalg.norm(ins.position)
        assert position_error > 1.0  # Should drift more than 1m in 100s

    def test_velocity_drift_rate(self):
        """Test velocity drift rate."""
        ins = INS()

        accel = np.array([0.0, 0.0, -9.81])  # stationary specific force
        gyro = np.array([0.0, 0.0, 0.0])
        dt = 1.0

        # Record initial velocity
        initial_velocity = ins.velocity.copy()

        # Propagate for 10 seconds
        for _ in range(10):
            ins.update(accel, gyro, dt)

        # Velocity should have changed due to bias and noise
        velocity_change = np.linalg.norm(ins.velocity - initial_velocity)
        assert velocity_change > 0.001  # Some drift should occur


class TestIMUConfig:
    """Test IMU configuration and parameters."""

    def test_tactical_grade_config(self):
        """Test tactical grade IMU configuration."""
        config = IMUConfig(
            gyro_noise_density=0.01,
            accel_noise_density=0.001,
            gyro_bias_instability=0.001,
            accel_bias_instability=0.0001
        )

        assert config.gyro_noise_density == 0.01
        assert config.accel_noise_density == 0.001
        assert config.gyro_bias_instability == 0.001
        assert config.accel_bias_instability == 0.0001

    def test_navigation_grade_config(self):
        """Test navigation grade IMU configuration (better performance)."""
        config = IMUConfig(
            gyro_noise_density=0.001,
            accel_noise_density=0.0001,
            gyro_bias_instability=0.0001,
            accel_bias_instability=0.00001
        )

        # Navigation grade should have lower noise
        assert config.gyro_noise_density < 0.01
        assert config.accel_noise_density < 0.001


class TestINSIntegration:
    """Integration tests for complete INS scenarios."""

    def test_full_yaw_rotation_returns_to_identity(self):
        """A full 2*pi yaw rotation should return the DCM to near-identity."""
        ins = INS()

        angular_velocity = 0.1  # rad/s yaw rate
        dt = 0.1
        num_steps = int((2 * np.pi / angular_velocity) / dt)  # one full turn

        accel = np.array([0.0, 0.0, -9.81])  # stationary specific force
        gyro = np.array([0.0, 0.0, angular_velocity])

        for _ in range(num_steps):
            ins.update(accel, gyro, dt)

        # Orientation should be back near identity (small noise/integration
        # error tolerated). Compare via the rotation angle of R.
        R = ins.orientation
        rotation_angle = np.arccos(np.clip((np.trace(R) - 1.0) / 2.0, -1.0, 1.0))
        assert rotation_angle < np.radians(10.0)

    def test_long_duration_simulation(self):
        """Test INS over extended duration."""
        config = IMUConfig(
            gyro_noise_density=0.01,
            accel_noise_density=0.001
        )
        ins = INS(imu_config=config)

        accel = np.array([0.0, 0.0, -9.81])  # stationary specific force
        gyro = np.array([0.0, 0.0, 0.0])
        dt = 1.0

        # Run for 1 hour
        for _ in range(3600):
            ins.update(accel, gyro, dt)

        # Position error should grow unbounded
        position_error = np.linalg.norm(ins.position)
        assert position_error > 10.0  # Should drift significantly


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
