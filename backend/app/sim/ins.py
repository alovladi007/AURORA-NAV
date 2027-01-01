"""
INS (Inertial Navigation System) simulator using strapdown integration.

Demonstrates unbounded position drift from IMU errors without aiding.
"""
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
from numpy.typing import NDArray

from app.sim.imu import IMUConfig, IMUSimulator, compute_specific_force
from app.sim.motion import VehicleState
from app.sim.utils import euler_to_dcm, skew_symmetric


class INS:
    """
    Simple INS class for API compatibility.
    Provides expected interface for simulations.py endpoints.
    """

    def __init__(self,
                 imu_config: IMUConfig = None,
                 initial_position: NDArray[np.float64] = None,
                 initial_velocity: NDArray[np.float64] = None,
                 seed: int | np.random.SeedSequence | None = None):
        """Initialize INS with optional IMU config and initial state."""
        self.position = (np.asarray(initial_position, dtype=float).copy()
                         if initial_position is not None else np.zeros(3))  # [north, east, down]
        self.velocity = (np.asarray(initial_velocity, dtype=float).copy()
                         if initial_velocity is not None else np.zeros(3))  # [vn, ve, vd]
        self.orientation = np.eye(3)  # DCM (body to NED)
        self.accel_bias = np.zeros(3)
        self.gyro_bias = np.zeros(3)
        self.imu_config = imu_config
        self.rng = np.random.default_rng(seed)

        # Store IMU noise parameters if config provided
        if imu_config:
            self.gyro_noise = imu_config.gyro_noise_density
            self.accel_noise = imu_config.accel_noise_density
        else:
            self.gyro_noise = 0.01
            self.accel_noise = 0.001

    def update(self, accel: NDArray[np.float64], gyro: NDArray[np.float64], dt: float):
        """
        Update INS state with IMU measurements.

        Args:
            accel: Accelerometer measurement [ax, ay, az] (m/s^2)
            gyro: Gyroscope measurement [p, q, r] (rad/s)
            dt: Time step (seconds)
        """
        # Add sensor noise
        gyro_noisy = gyro + self.rng.normal(0, self.gyro_noise, 3) * np.sqrt(dt)
        accel_noisy = accel + self.rng.normal(0, self.accel_noise, 3) * np.sqrt(dt)

        # Update orientation using small angle approximation
        skew = skew_symmetric(gyro_noisy * dt)
        self.orientation = self.orientation @ (np.eye(3) + skew)

        # Re-orthonormalize using SVD
        u, _, vt = np.linalg.svd(self.orientation)
        self.orientation = u @ vt

        # Transform accelerometer to NED and add gravity
        accel_ned = self.orientation @ accel_noisy
        accel_ned[2] += 9.81  # Add gravity (positive down)

        # Update velocity and position
        self.velocity += accel_ned * dt
        self.position += self.velocity * dt

        return self

    def reset(self):
        """Reset INS state to initial conditions."""
        self.position = np.zeros(3)
        self.velocity = np.zeros(3)
        self.orientation = np.eye(3)


@dataclass
class INSState:
    """
    INS navigation state estimate.
    """
    time: float
    position: NDArray[np.float64]  # [north, east, down] in meters
    velocity: NDArray[np.float64]  # [vn, ve, vd] in m/s
    attitude: NDArray[np.float64]  # [roll, pitch, yaw] in radians

    # Biases (estimated or nominal)
    accel_bias: NDArray[np.float64]  # [bax, bay, baz] in m/s^2
    gyro_bias: NDArray[np.float64]  # [bgx, bgy, bgz] in rad/s

    def copy(self) -> 'INSState':
        """Create a deep copy."""
        return INSState(
            time=self.time,
            position=self.position.copy(),
            velocity=self.velocity.copy(),
            attitude=self.attitude.copy(),
            accel_bias=self.accel_bias.copy(),
            gyro_bias=self.gyro_bias.copy()
        )


class StrapdownINS:
    """
    Strapdown INS mechanization.

    Integrates IMU measurements to estimate position, velocity, and attitude.
    Without corrections, demonstrates typical 1-2% of distance traveled drift.
    """

    def __init__(self,
                 initial_state: INSState,
                 dt: float = 0.01):
        """
        Initialize strapdown INS.

        Args:
            initial_state: Initial navigation state
            dt: Integration time step (seconds)
        """
        self.state = initial_state.copy()
        self.dt = dt

    def update(self,
               accel_meas: NDArray[np.float64],
               gyro_meas: NDArray[np.float64]) -> INSState:
        """
        Strapdown INS update with IMU measurements.

        Mechanization equations:
        1. Attitude update from gyroscopes
        2. Velocity update from accelerometers (transformed to NED)
        3. Position update from velocity

        Args:
            accel_meas: Accelerometer measurement [ax, ay, az] (m/s^2)
            gyro_meas: Gyroscope measurement [p, q, r] (rad/s)

        Returns:
            Updated INS state
        """
        # Compensate for known biases (if any)
        accel_comp = accel_meas - self.state.accel_bias
        gyro_comp = gyro_meas - self.state.gyro_bias

        # Current attitude
        roll, pitch, yaw = self.state.attitude

        # 1. Attitude update
        # Transform angular velocity to Euler rate
        # [phi_dot, theta_dot, psi_dot] = T * [p, q, r]
        p, q, r = gyro_comp

        T = np.array([
            [1, np.sin(roll) * np.tan(pitch), np.cos(roll) * np.tan(pitch)],
            [0, np.cos(roll), -np.sin(roll)],
            [0, np.sin(roll) / np.cos(pitch), np.cos(roll) / np.cos(pitch)]
        ])

        euler_rate = T @ gyro_comp
        attitude_new = self.state.attitude + euler_rate * self.dt

        # Wrap angles
        attitude_new[0] = np.arctan2(np.sin(attitude_new[0]), np.cos(attitude_new[0]))
        attitude_new[1] = np.arctan2(np.sin(attitude_new[1]), np.cos(attitude_new[1]))
        attitude_new[2] = np.arctan2(np.sin(attitude_new[2]), np.cos(attitude_new[2]))

        # 2. Velocity update
        # Transform specific force to NED frame and add gravity
        dcm = euler_to_dcm(roll, pitch, yaw)
        specific_force_ned = dcm @ accel_comp

        gravity_ned = np.array([0.0, 0.0, 9.81])
        accel_ned = specific_force_ned + gravity_ned

        velocity_new = self.state.velocity + accel_ned * self.dt

        # 3. Position update
        position_new = self.state.position + self.state.velocity * self.dt

        # Update state
        self.state = INSState(
            time=self.state.time + self.dt,
            position=position_new,
            velocity=velocity_new,
            attitude=attitude_new,
            accel_bias=self.state.accel_bias,
            gyro_bias=self.state.gyro_bias
        )

        return self.state.copy()

    def get_state(self) -> INSState:
        """Get current state."""
        return self.state.copy()

    def set_bias_estimates(self,
                           accel_bias: NDArray[np.float64],
                           gyro_bias: NDArray[np.float64]) -> None:
        """
        Update bias estimates (typically from Kalman filter).

        Args:
            accel_bias: Accelerometer bias estimate (m/s^2)
            gyro_bias: Gyroscope bias estimate (rad/s)
        """
        self.state.accel_bias = accel_bias.copy()
        self.state.gyro_bias = gyro_bias.copy()


def simulate_ins_trajectory(true_states: List[VehicleState],
                             imu_simulator: IMUSimulator,
                             initial_alignment_perfect: bool = True) -> Tuple[List[INSState],
                                                                              List[VehicleState]]:
    """
    Simulate INS trajectory with IMU errors.

    Demonstrates position drift from IMU imperfections.

    Args:
        true_states: List of true vehicle states
        imu_simulator: IMU simulator with error model
        initial_alignment_perfect: If True, start with perfect alignment
                                     If False, add initial attitude errors

    Returns:
        Tuple of (ins_states, true_states)
        ins_states: Estimated states from INS
        true_states: Input true states (for comparison)
    """
    if len(true_states) == 0:
        return [], []

    # Initial state
    initial_true = true_states[0]

    if initial_alignment_perfect:
        initial_attitude = initial_true.attitude.copy()
    else:
        # Add initial alignment errors (typical: 0.1 deg in level, 0.5 deg in heading)
        rng = imu_simulator.alignment_rng
        initial_attitude = initial_true.attitude + np.array([
            np.radians(rng.normal(0, 0.1)),  # roll error
            np.radians(rng.normal(0, 0.1)),  # pitch error
            np.radians(rng.normal(0, 0.5)),  # yaw error
        ])

    initial_ins_state = INSState(
        time=initial_true.time,
        position=initial_true.position.copy(),
        velocity=initial_true.velocity.copy(),
        attitude=initial_attitude,
        accel_bias=np.zeros(3),
        gyro_bias=np.zeros(3)
    )

    # Integrate at the trajectory's time step — NOT the IMU's internal rate.
    # Using imu_simulator.dt (e.g. 0.01 s at 100 Hz) while true states step
    # at 1 s made position integrate 100x too slowly, so the "drift" was
    # dominated by an artificial under-integration error ~ the path length.
    if len(true_states) > 1:
        traj_dt = true_states[1].time - true_states[0].time
    else:
        traj_dt = imu_simulator.dt
    ins = StrapdownINS(initial_ins_state, dt=traj_dt)

    ins_states = [initial_ins_state]

    # Integrate INS
    for i in range(1, len(true_states)):
        true_state = true_states[i]

        # Generate IMU measurement from true state
        specific_force_true = compute_specific_force(
            np.zeros(3),  # Assume constant velocity for specific force
            true_state.attitude[0],
            true_state.attitude[1],
            true_state.attitude[2]
        )

        # For proper specific force, compute acceleration
        if i > 0:
            dt = true_state.time - true_states[i-1].time
            accel_ned = (true_state.velocity - true_states[i-1].velocity) / dt
            specific_force_true = compute_specific_force(
                accel_ned,
                true_state.attitude[0],
                true_state.attitude[1],
                true_state.attitude[2]
            )

        # IMU measurement
        accel_meas, gyro_meas = imu_simulator.measure(
            specific_force_true,
            true_state.angular_velocity
        )

        # INS update
        ins_state = ins.update(accel_meas, gyro_meas)
        ins_states.append(ins_state)

    return ins_states, true_states


def compute_ins_errors(ins_states: List[INSState],
                       true_states: List[VehicleState]) -> dict:
    """
    Compute INS errors relative to true trajectory.

    Args:
        ins_states: INS estimated states
        true_states: True vehicle states

    Returns:
        Dictionary with error statistics
    """
    n = min(len(ins_states), len(true_states))

    position_errors = np.zeros((n, 3))
    velocity_errors = np.zeros((n, 3))
    attitude_errors = np.zeros((n, 3))
    horizontal_errors = np.zeros(n)
    vertical_errors = np.zeros(n)

    for i in range(n):
        # Position error
        pos_err = ins_states[i].position - true_states[i].position
        position_errors[i] = pos_err
        horizontal_errors[i] = np.linalg.norm(pos_err[:2])
        vertical_errors[i] = abs(pos_err[2])

        # Velocity error
        velocity_errors[i] = ins_states[i].velocity - true_states[i].velocity

        # Attitude error (wrapped)
        att_err = ins_states[i].attitude - true_states[i].attitude
        attitude_errors[i] = np.array([
            np.arctan2(np.sin(att_err[0]), np.cos(att_err[0])),
            np.arctan2(np.sin(att_err[1]), np.cos(att_err[1])),
            np.arctan2(np.sin(att_err[2]), np.cos(att_err[2]))
        ])

    # Compute distance traveled
    distance_traveled = 0.0
    for i in range(1, n):
        dt = true_states[i].time - true_states[i-1].time
        speed = np.linalg.norm(true_states[i].velocity)
        distance_traveled += speed * dt

    # Final errors
    final_horizontal_error = horizontal_errors[-1]
    final_vertical_error = vertical_errors[-1]

    # Drift percentage
    drift_percent = (final_horizontal_error / distance_traveled * 100.0
                     if distance_traveled > 0 else 0.0)

    # JSON-serializable output (numpy arrays break FastAPI response encoding)
    return {
        'position_errors': position_errors.tolist(),
        'velocity_errors': velocity_errors.tolist(),
        'attitude_errors': attitude_errors.tolist(),
        'horizontal_errors': horizontal_errors.tolist(),
        'vertical_errors': vertical_errors.tolist(),
        'final_horizontal_error_m': float(final_horizontal_error),
        'final_vertical_error_m': float(final_vertical_error),
        'distance_traveled_m': float(distance_traveled),
        'drift_percent': float(drift_percent),
        'final_attitude_error_deg': np.degrees(attitude_errors[-1]).tolist(),
        'max_horizontal_error_m': float(np.max(horizontal_errors)),
        'rms_horizontal_error_m': float(np.sqrt(np.mean(horizontal_errors**2)))
    }
