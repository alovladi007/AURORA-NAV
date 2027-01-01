"""
DVL (Doppler Velocity Log) sensor model.

4-beam Janus configuration for bottom-track velocity measurements.
The demo compares estimated drift with and without bottom-track measurements.
"""
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np
from numpy.typing import NDArray

from app.sim.utils import euler_to_dcm


@dataclass
class DVLConfig:
    """
    DVL sensor configuration.
    """
    # Measurement rate
    rate_hz: float = 5.0

    # Accuracy
    velocity_noise_std: float = 0.01  # m/s (standard deviation)
    velocity_noise_std_ms: float = None  # Alias for API compatibility
    velocity_scale_error: float = 0.002  # fractional (0.2%)

    # Beam geometry (Janus configuration)
    beam_angle_deg: float = 30.0  # degrees from vertical

    # Altitude limits
    min_altitude_m: float = 0.5  # meters
    max_altitude_m: float = 200.0  # meters

    # Dropouts
    dropout_probability: float = 0.01  # 1% chance of measurement failure

    def __post_init__(self):
        """Handle parameter aliases (keep both names in sync)."""
        if self.velocity_noise_std_ms is not None:
            self.velocity_noise_std = self.velocity_noise_std_ms
        else:
            self.velocity_noise_std_ms = self.velocity_noise_std

    @classmethod
    def standard(cls) -> 'DVLConfig':
        """Standard commercial DVL (e.g., Teledyne RDI)."""
        return cls(
            rate_hz=5.0,
            velocity_noise_std=0.01,
            velocity_scale_error=0.002,
            max_altitude_m=200.0
        )

    @classmethod
    def high_accuracy(cls) -> 'DVLConfig':
        """High-accuracy DVL."""
        return cls(
            rate_hz=10.0,
            velocity_noise_std=0.005,
            velocity_scale_error=0.001,
            max_altitude_m=300.0
        )


class DVLSimulator:
    """
    Simulates DVL measurements.

    DVL measures velocity relative to seafloor using Doppler shift
    from acoustic beams. Returns velocity in body frame or earth frame.
    """

    def __init__(self, config: DVLConfig, seed: Optional[int] = None):
        """
        Initialize DVL simulator.

        Args:
            config: DVL configuration
            seed: Random seed for reproducibility
        """
        self.config = config
        self.rng = np.random.default_rng(seed)

        # Scale factor (fixed per simulation)
        self.scale_factor = 1.0 + self.rng.normal(0, config.velocity_scale_error)

    def measure(self,
                velocity_body: NDArray[np.float64],
                altitude: float,
                roll: float = 0.0,
                pitch: float = 0.0) -> Tuple[Optional[NDArray[np.float64]], bool]:
        """
        Generate DVL velocity measurement.

        Args:
            velocity_body: True velocity in body frame [vx, vy, vz] (m/s)
            altitude: Altitude above seafloor (m)
            roll: Roll angle (rad) - affects beam geometry
            pitch: Pitch angle (rad) - affects beam geometry

        Returns:
            Tuple of (velocity_measurement, valid)
            velocity_measurement: Measured velocity in body frame (m/s) or None if invalid
            valid: True if measurement is valid
        """
        # Check altitude limits
        if altitude < self.config.min_altitude_m or altitude > self.config.max_altitude_m:
            return None, False

        # Check for dropout
        if self.rng.random() < self.config.dropout_probability:
            return None, False

        # Apply scale factor and noise
        noise = self.rng.normal(0, self.config.velocity_noise_std, 3)
        velocity_meas = self.scale_factor * velocity_body + noise

        return velocity_meas, True

    def measure_ned(self,
                    velocity_ned: NDArray[np.float64],
                    altitude: float,
                    roll: float,
                    pitch: float,
                    yaw: float) -> Tuple[Optional[NDArray[np.float64]], bool]:
        """
        Measure velocity given NED velocity and attitude.

        Transforms to body frame, measures, then returns in body frame.

        Args:
            velocity_ned: True velocity in NED frame [vn, ve, vd] (m/s)
            altitude: Altitude above seafloor (m)
            roll, pitch, yaw: Attitude in radians

        Returns:
            Tuple of (velocity_body_meas, valid)
        """
        # Transform NED velocity to body frame
        dcm = euler_to_dcm(roll, pitch, yaw)
        velocity_body_true = dcm.T @ velocity_ned

        # Measure in body frame
        return self.measure(velocity_body_true, altitude, roll, pitch)

    def get_coverage_altitude_range(self) -> Tuple[float, float]:
        """
        Get altitude range for valid measurements.

        Returns:
            Tuple of (min_altitude, max_altitude) in meters
        """
        return self.config.min_altitude_m, self.config.max_altitude_m


def compute_altitude_from_depth(depth: float, seafloor_depth: float) -> float:
    """
    Compute altitude above seafloor from vehicle depth.

    Args:
        depth: Vehicle depth (negative down, meters)
        seafloor_depth: Seafloor depth (negative down, meters)

    Returns:
        Altitude above seafloor (positive, meters)
    """
    # Both depths are negative below the surface. A vehicle at -50 m is
    # 50 m above a floor at -100 m. Negative altitude remains out of range.
    return depth - seafloor_depth


def dvl_aided_navigation(velocity_ins: NDArray[np.float64],
                          velocity_dvl: NDArray[np.float64],
                          dvl_weight: float = 0.8) -> NDArray[np.float64]:
    """
    Simple DVL-aided velocity correction.

    Blends INS and DVL velocities. In practice, use Kalman filter.

    Args:
        velocity_ins: INS velocity estimate [vx, vy, vz] (m/s)
        velocity_dvl: DVL velocity measurement [vx, vy, vz] (m/s)
        dvl_weight: Weight for DVL (0 to 1), typically 0.7-0.9

    Returns:
        Corrected velocity estimate (m/s)
    """
    ins_weight = 1.0 - dvl_weight
    return ins_weight * velocity_ins + dvl_weight * velocity_dvl


def simulate_dvl_aided_trajectory(true_states: list,
                                   ins_states: list,
                                   dvl_simulator: 'DVLSimulator',
                                   seafloor_depth: float = -100.0) -> Tuple[list, list]:
    """
    Simulate DVL-aided INS navigation.

    Applies DVL velocity corrections to reduce drift.

    Args:
        true_states: List of true VehicleState objects
        ins_states: List of INS estimates (without aiding)
        dvl_simulator: DVL simulator
        seafloor_depth: Constant seafloor depth (negative down, meters)

    Returns:
        Tuple of (aided_states, dvl_measurements)
        aided_states: Corrected INS states with DVL aiding
        dvl_measurements: List of DVL measurements (None for invalid)
    """
    from app.sim.ins import INSState

    if len(true_states) == 0 or len(ins_states) == 0:
        return [], []

    aided_states = [ins_states[0].copy()]
    dvl_measurements = [None]

    # Correction accumulator for position drift
    velocity_correction_accumulated = np.zeros(3)

    for i in range(1, len(true_states)):
        true_state = true_states[i]
        ins_state = ins_states[i]

        # Compute altitude
        altitude = compute_altitude_from_depth(true_state.position[2], seafloor_depth)

        # Get DVL measurement
        dvl_vel_body, valid = dvl_simulator.measure_ned(
            true_state.velocity,
            altitude,
            true_state.attitude[0],
            true_state.attitude[1],
            true_state.attitude[2]
        )

        if valid and dvl_vel_body is not None:
            # Transform DVL measurement to NED frame
            dcm = euler_to_dcm(
                ins_state.attitude[0],
                ins_state.attitude[1],
                ins_state.attitude[2]
            )
            dvl_vel_ned = dcm @ dvl_vel_body

            # Velocity correction
            velocity_correction = dvl_vel_ned - ins_state.velocity

            # Apply correction (blend)
            dvl_weight = 0.8
            corrected_velocity = ins_state.velocity + dvl_weight * velocity_correction

            # Accumulate velocity correction for position
            dt = true_state.time - true_states[i-1].time
            velocity_correction_accumulated += velocity_correction * dt

            dvl_measurements.append(dvl_vel_ned)
        else:
            # No DVL correction
            corrected_velocity = ins_state.velocity.copy()
            dvl_measurements.append(None)

        # Apply position correction from accumulated velocity errors
        corrected_position = ins_state.position + 0.5 * velocity_correction_accumulated

        # Create aided state
        aided_state = INSState(
            time=ins_state.time,
            position=corrected_position,
            velocity=corrected_velocity,
            attitude=ins_state.attitude.copy(),
            accel_bias=ins_state.accel_bias.copy(),
            gyro_bias=ins_state.gyro_bias.copy()
        )
        aided_states.append(aided_state)

    return aided_states, dvl_measurements


@dataclass
class DVLMeasurement:
    """DVL measurement result for API compatibility."""
    velocity: NDArray[np.float64]
    bottom_lock: bool
    altitude: float = 0.0


class DVL:
    """
    Simple DVL class for API compatibility.
    Wrapper around DVLSimulator with deterministic bottom-lock semantics.
    """

    def __init__(self, config: Optional[DVLConfig] = None, seed: Optional[int] = 0):
        """Initialize DVL. Uses a default config and fixed seed if not given."""
        self.config = config if config is not None else DVLConfig()
        self.simulator = DVLSimulator(self.config, seed=seed)

    def measure(self,
                velocity: NDArray[np.float64],
                altitude: float,
                orientation: NDArray[np.float64] = None) -> DVLMeasurement:
        """
        Measure velocity.

        Bottom lock is determined deterministically from the altitude limits
        (no random dropout in this wrapper). Without bottom lock the DVL
        reports zero velocity — it must never leak the true input velocity.

        Args:
            velocity: True velocity [vx, vy, vz] (NED if orientation given,
                      otherwise treated as body frame)
            altitude: Altitude above seafloor (m)
            orientation: Optional DCM (body->NED); velocity is transformed
                         into the body frame before measurement.

        Returns:
            DVLMeasurement with velocity and bottom_lock status
        """
        velocity = np.asarray(velocity, dtype=float)

        # Deterministic bottom-lock check from altitude limits
        if altitude < self.config.min_altitude_m or altitude > self.config.max_altitude_m:
            return DVLMeasurement(velocity=np.zeros(3), bottom_lock=False, altitude=altitude)

        # Transform NED velocity into body frame if an orientation is given
        vel_body = velocity if orientation is None else np.asarray(orientation).T @ velocity

        noise = self.simulator.rng.normal(0, self.config.velocity_noise_std, 3)
        vel_meas = self.simulator.scale_factor * vel_body + noise

        return DVLMeasurement(velocity=vel_meas, bottom_lock=True, altitude=altitude)


def compute_dvl_aiding_improvement(ins_states: list,
                                    aided_states: list,
                                    true_states: list) -> dict:
    """
    Compute improvement from DVL aiding.

    Args:
        ins_states: INS-only estimates
        aided_states: DVL-aided estimates
        true_states: True states

    Returns:
        Dictionary with improvement metrics
    """
    n = min(len(ins_states), len(aided_states), len(true_states))

    ins_errors = np.zeros(n)
    aided_errors = np.zeros(n)

    for i in range(n):
        ins_pos_err = ins_states[i].position - true_states[i].position
        ins_errors[i] = np.linalg.norm(ins_pos_err[:2])

        aided_pos_err = aided_states[i].position - true_states[i].position
        aided_errors[i] = np.linalg.norm(aided_pos_err[:2])

    # Compute distance traveled
    distance_traveled = 0.0
    for i in range(1, n):
        dt = true_states[i].time - true_states[i-1].time
        speed = np.linalg.norm(true_states[i].velocity)
        distance_traveled += speed * dt

    return {
        'ins_only_final_error_m': ins_errors[-1],
        'dvl_aided_final_error_m': aided_errors[-1],
        'ins_only_drift_percent': (ins_errors[-1] / distance_traveled * 100.0
                                     if distance_traveled > 0 else 0.0),
        'dvl_aided_drift_percent': (aided_errors[-1] / distance_traveled * 100.0
                                     if distance_traveled > 0 else 0.0),
        'improvement_factor': ins_errors[-1] / aided_errors[-1] if aided_errors[-1] > 0 else np.inf,
        'distance_traveled_m': distance_traveled,
        'ins_rms_error_m': np.sqrt(np.mean(ins_errors**2)),
        'aided_rms_error_m': np.sqrt(np.mean(aided_errors**2))
    }
