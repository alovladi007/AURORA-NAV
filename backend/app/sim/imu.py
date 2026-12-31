"""
IMU (Inertial Measurement Unit) sensor model.

Simulates accelerometer and gyroscope measurements with realistic error characteristics:
- Bias and bias instability
- Random walk
- Measurement noise
- Scale factor errors
"""
from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np
from numpy.typing import NDArray


@dataclass
class IMUConfig:
    """
    IMU sensor configuration and error parameters.

    Based on typical IMU specifications:
    - Consumer grade: MEMS IMU
    - Tactical grade: Mid-range IMU
    - Navigation grade: High-quality fiber-optic gyro (FOG)
    """
    # Sampling rate
    rate_hz: float = 100.0

    # Accelerometer parameters
    accel_noise_density: float = 50e-6  # g/√Hz (micro-g per root-Hz)
    accel_bias_instability: float = 10e-6  # g
    accel_random_walk: float = 10e-6  # g/√Hz
    accel_scale_factor_error: float = 100e-6  # ppm (parts per million)

    # Gyroscope parameters
    gyro_noise_density: float = 0.01  # deg/√hr (degrees per root-hour)
    gyro_bias_instability: float = 0.01  # deg/hr
    gyro_random_walk: float = 0.001  # deg/√hr
    gyro_scale_factor_error: float = 100e-6  # ppm

    # Initial biases
    accel_bias_init: NDArray[np.float64] | None = None  # [bax, bay, baz] in m/s^2
    gyro_bias_init: NDArray[np.float64] | None = None  # [bgx, bgy, bgz] in rad/s

    @classmethod
    def consumer_grade(cls) -> 'IMUConfig':
        """Consumer-grade MEMS IMU (e.g., smartphone)."""
        return cls(
            rate_hz=100.0,
            accel_noise_density=200e-6,
            accel_bias_instability=50e-6,
            accel_random_walk=50e-6,
            gyro_noise_density=0.1,
            gyro_bias_instability=0.1,
            gyro_random_walk=0.01,
        )

    @classmethod
    def tactical_grade(cls) -> 'IMUConfig':
        """Tactical-grade IMU."""
        return cls(
            rate_hz=200.0,
            accel_noise_density=50e-6,
            accel_bias_instability=10e-6,
            accel_random_walk=10e-6,
            gyro_noise_density=0.01,
            gyro_bias_instability=0.01,
            gyro_random_walk=0.001,
        )

    @classmethod
    def navigation_grade(cls) -> 'IMUConfig':
        """Navigation-grade IMU (high-quality FOG)."""
        return cls(
            rate_hz=200.0,
            accel_noise_density=10e-6,
            accel_bias_instability=1e-6,
            accel_random_walk=1e-6,
            gyro_noise_density=0.001,
            gyro_bias_instability=0.001,
            gyro_random_walk=0.0001,
        )


class IMUSimulator:
    """
    Simulates IMU measurements with realistic errors.

    The IMU measures:
    - Specific force (acceleration - gravity) in body frame
    - Angular velocity in body frame
    """

    def __init__(self, config: IMUConfig, seed: int | None = None):
        """
        Initialize IMU simulator.

        Args:
            config: IMU configuration
            seed: Random seed for reproducibility
        """
        self.config = config
        # Toggling initial misalignment must leave the recorded sensor noise unchanged.
        self.rng = np.random.default_rng(seed)
        self.alignment_rng = self.rng.spawn(1)[0]

        # Time step
        self.dt = 1.0 / config.rate_hz

        # Initialize biases
        if config.accel_bias_init is not None:
            self.accel_bias = config.accel_bias_init.copy()
        else:
            # Random initial bias within instability range
            self.accel_bias = self.rng.normal(
                0, config.accel_bias_instability * 9.81, 3
            )

        if config.gyro_bias_init is not None:
            self.gyro_bias = config.gyro_bias_init.copy()
        else:
            # Random initial bias within instability range
            gyro_bias_rad = np.radians(config.gyro_bias_instability / 3600.0)  # deg/hr to rad/s
            self.gyro_bias = self.rng.normal(0, gyro_bias_rad, 3)

        # Scale factor errors (fixed per simulation)
        self.accel_scale_factor = 1.0 + self.rng.normal(
            0, config.accel_scale_factor_error, 3
        )
        self.gyro_scale_factor = 1.0 + self.rng.normal(
            0, config.gyro_scale_factor_error, 3
        )

        # Convert noise densities to standard deviations
        self.accel_noise_std = config.accel_noise_density * 9.81 * np.sqrt(config.rate_hz)
        # ARW (deg/sqrt(hr)) -> per-sample rate noise std (deg/s):
        # sigma = ARW / sqrt(dt_hr)·(1/3600) = ARW * sqrt(rate_hz / 3600).
        # The previous sqrt(3600/rate_hz) was inverted, overstating gyro
        # noise 36x at 100 Hz and 60x at 1 Hz.
        gyro_noise_deg_s = config.gyro_noise_density * np.sqrt(config.rate_hz / 3600.0)
        self.gyro_noise_std = np.radians(gyro_noise_deg_s)

        # Random walk for bias evolution. Sized so the bias diffuses to
        # ~bias_instability over a ~1 hr correlation time, keeping the
        # in-run drift consistent with the instability spec. The previous
        # sqrt(dt) scaling let the bias diffuse to ~22x the instability
        # within a single 500 s run, exploding position drift far beyond
        # the textbook 1-2% of distance traveled.
        self.accel_bias_walk_std = (
            config.accel_bias_instability * 9.81 * np.sqrt(self.dt / 3600.0)
        )
        gyro_bias_deg_s = np.radians(config.gyro_bias_instability / 3600.0)
        self.gyro_bias_walk_std = gyro_bias_deg_s * np.sqrt(self.dt / 3600.0)

    def measure(self,
                specific_force_true: NDArray[np.float64],
                angular_velocity_true: NDArray[np.float64]) -> Tuple[NDArray[np.float64],
                                                                      NDArray[np.float64]]:
        """
        Generate IMU measurement from true values.

        Args:
            specific_force_true: True specific force in body frame [fx, fy, fz] (m/s^2)
            angular_velocity_true: True angular velocity in body frame [p, q, r] (rad/s)

        Returns:
            Tuple of (accel_meas, gyro_meas)
            accel_meas: Accelerometer measurement [ax, ay, az] (m/s^2)
            gyro_meas: Gyroscope measurement [p, q, r] (rad/s)
        """
        # Evolve biases (random walk)
        self.accel_bias += self.rng.normal(0, self.accel_bias_walk_std, 3)
        self.gyro_bias += self.rng.normal(0, self.gyro_bias_walk_std, 3)

        # Add measurement noise
        accel_noise = self.rng.normal(0, self.accel_noise_std, 3)
        gyro_noise = self.rng.normal(0, self.gyro_noise_std, 3)

        # Apply errors
        accel_meas = (self.accel_scale_factor * specific_force_true +
                      self.accel_bias + accel_noise)

        gyro_meas = (self.gyro_scale_factor * angular_velocity_true +
                     self.gyro_bias + gyro_noise)

        return accel_meas, gyro_meas

    def get_bias(self) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Get current bias values.

        Returns:
            Tuple of (accel_bias, gyro_bias)
        """
        return self.accel_bias.copy(), self.gyro_bias.copy()

    def reset_bias(self) -> None:
        """Reset biases to zero."""
        self.accel_bias = np.zeros(3)
        self.gyro_bias = np.zeros(3)


def compute_specific_force(accel_ned: NDArray[np.float64],
                           roll: float,
                           pitch: float,
                           yaw: float) -> NDArray[np.float64]:
    """
    Compute specific force in body frame from acceleration in NED frame.

    Specific force = measured acceleration - gravity

    Args:
        accel_ned: Acceleration in NED frame [an, ae, ad] (m/s^2)
        roll, pitch, yaw: Attitude in radians

    Returns:
        Specific force in body frame [fx, fy, fz] (m/s^2)
    """
    from app.sim.utils import euler_to_dcm

    # Gravity in NED
    gravity_ned = np.array([0.0, 0.0, 9.81])

    # Specific force in NED
    specific_force_ned = accel_ned - gravity_ned

    # Transform to body frame
    dcm_nb = euler_to_dcm(roll, pitch, yaw)  # NED to body
    dcm_bn = dcm_nb.T  # Body to NED

    specific_force_body = dcm_bn @ specific_force_ned

    return specific_force_body


def compute_true_angular_velocity(angular_velocity: NDArray[np.float64]) -> NDArray[np.float64]:
    """
    Get true angular velocity (for simulation, this is identity).

    In reality, need to account for Earth rotation and transport rate.
    For underwater vehicles at moderate latitudes and speeds, this is negligible.

    Args:
        angular_velocity: Angular velocity [p, q, r] (rad/s)

    Returns:
        Angular velocity (rad/s)
    """
    return angular_velocity


def imu_specification_to_dict(config: IMUConfig) -> Dict:
    """
    Convert IMU config to dictionary for API responses.

    Args:
        config: IMU configuration

    Returns:
        Dictionary representation
    """
    return {
        'rate_hz': config.rate_hz,
        'accel_noise_density': config.accel_noise_density,
        'accel_bias_instability': config.accel_bias_instability,
        'accel_random_walk': config.accel_random_walk,
        'gyro_noise_density': config.gyro_noise_density,
        'gyro_bias_instability': config.gyro_bias_instability,
        'gyro_random_walk': config.gyro_random_walk,
    }


def simulate_imu_measurements(duration: float = 3600.0,
                               sample_rate: float = 100.0,
                               accel_noise: float = 0.01,
                               gyro_noise: float = 0.001,
                               seed: int = 42) -> Dict:
    """
    Generate stationary IMU measurements and characterize their noise.

    Simulates a bench-static IMU (specific force = -g, zero rotation) with
    white noise plus bias random walk, then runs Allan-variance
    characterization on the result.

    Args:
        duration: Test duration in seconds (capped for API responsiveness)
        sample_rate: Sample rate in Hz
        accel_noise: Accelerometer white-noise std (m/s^2)
        gyro_noise: Gyroscope white-noise std (rad/s)
        seed: Random seed

    Returns:
        Dict with decimated time series, per-axis statistics, and
        Allan-variance characterization.
    """
    rng = np.random.default_rng(seed)

    # Cap total samples so the endpoint stays responsive
    duration = float(np.clip(duration, 10.0, 7200.0))
    sample_rate = float(np.clip(sample_rate, 1.0, 1000.0))
    n = int(min(duration * sample_rate, 200_000))
    dt = 1.0 / sample_rate
    t = np.arange(n) * dt

    # Bias random walk (integrated white noise)
    accel_bias_walk = np.cumsum(rng.normal(0, accel_noise * 0.01, (n, 3)), axis=0) * np.sqrt(dt)
    gyro_bias_walk = np.cumsum(rng.normal(0, gyro_noise * 0.01, (n, 3)), axis=0) * np.sqrt(dt)

    # Static specific force (reaction to gravity) + noise + bias
    accel_true = np.tile(np.array([0.0, 0.0, -9.81]), (n, 1))
    accel_data = accel_true + accel_bias_walk + rng.normal(0, accel_noise, (n, 3))
    gyro_data = gyro_bias_walk + rng.normal(0, gyro_noise, (n, 3))

    # Characterize with the Allan-variance module
    try:
        from app.sim.allan_variance import characterize_imu_from_data
        characterization = characterize_imu_from_data(
            gyro_data.T, accel_data.T, rate_hz=sample_rate
        )
    except Exception as e:  # characterization is best-effort
        characterization = {"error": f"Characterization failed: {e}"}

    # Decimate time series for transfer (<= 2000 points)
    stride = max(n // 2000, 1)
    idx = np.arange(0, n, stride)

    def _axes(data: NDArray[np.float64]) -> Dict:
        return {
            "x": data[idx, 0].tolist(),
            "y": data[idx, 1].tolist(),
            "z": data[idx, 2].tolist(),
        }

    return {
        "time_s": t[idx].tolist(),
        "accel": _axes(accel_data),
        "gyro": _axes(gyro_data),
        "statistics": {
            "accel_noise_std_measured": np.std(accel_data - accel_true, axis=0).tolist(),
            "gyro_noise_std_measured": np.std(gyro_data, axis=0).tolist(),
            "accel_noise_std_configured": accel_noise,
            "gyro_noise_std_configured": gyro_noise,
            "num_samples": int(n),
        },
        "characterization": characterization,
    }
